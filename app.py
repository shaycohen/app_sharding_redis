import json
import os
import random
import time

import redis

RABBIT_HOSTS = ["rabbit-1", "rabbit-2", "rabbit-3"]
INSTANCE_ID = os.environ.get("INSTANCE_ID", "unknown")

rdb = redis.Redis(host="redis", port=6379, decode_responses=True)

ASSIGN_SCRIPT = rdb.register_script("""
    local hosts = cjson.decode(ARGV[1])
    local key = KEYS[1]

    local existing = redis.call("GET", key)
    if existing then return existing end

    local minCount = math.huge
    local chosen = hosts[1]
    for _, h in ipairs(hosts) do
        local c = tonumber(redis.call("GET", "shard:count:" .. h)) or 0
        if c < minCount then
            minCount = c
            chosen = h
        end
    end

    redis.call("SET", key, chosen)
    redis.call("INCR", "shard:count:" .. chosen)
    return chosen
""")


def get_or_assign_shard(hostname: str) -> str:
    key = f"shard:hostname:{hostname}"
    existing = rdb.get(key)
    if existing:
        return existing
    return ASSIGN_SCRIPT(keys=[key], args=[json.dumps(RABBIT_HOSTS)])


def load_hostnames(path: str) -> list[str]:
    with open(path) as f:
        return [line.strip() for line in f if line.strip()]


def main():
    hostnames = load_hostnames("/app/hostnames.txt")
    print(f"[instance-{INSTANCE_ID}] started, loaded {len(hostnames)} hostnames", flush=True)

    # Wait for Redis to be ready
    while True:
        try:
            rdb.ping()
            break
        except Exception:
            print(f"[instance-{INSTANCE_ID}] waiting for redis...", flush=True)
            time.sleep(1)

    shard_history: dict[str, list[str]] = {}

    while True:
        hostname = random.choice(hostnames)
        shard = get_or_assign_shard(hostname)
        history = shard_history.setdefault(hostname, [])
        history.append(shard)
        consistent = all(s == shard for s in history)
        print(
            f"[instance-{INSTANCE_ID}] hostname={hostname:<20} shard={shard}"
            f"  history={history}"
            f"  consistent={consistent}",
            flush=True,
        )
        time.sleep(3)


if __name__ == "__main__":
    main()
