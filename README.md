# Redis App-Level Sharding — Hostname → Broker Assignment

A minimal, self-contained showcase of **application-level sharding using Redis** as a routing registry.

Given a hostname, the system deterministically returns the same broker (RabbitMQ node) every time — across multiple concurrent processes — using an atomic Lua script to prevent race conditions on first assignment.

---

## The Problem

When you have multiple broker nodes and multiple producers/consumers, you need a consistent answer to:

> _"Which broker node should this hostname talk to?"_

- The answer must be **the same** regardless of which process asks
- First-time assignments must be **race-condition safe** (two processes asking simultaneously must not get different answers)
- Assignment should be **load-balanced** across broker nodes

---

## How It Works

Redis acts as the routing registry with two key types:

```
shard:hostname:{hostname}  →  "rabbit-2"     # permanent assignment
shard:count:{rabbit-host}  →  4              # assignment counter per broker
```

**On every lookup:**
1. Check if `shard:hostname:{hostname}` exists → return it immediately (fast path)
2. If not, execute a **Lua script atomically** inside Redis:
   - Re-check for the key (race condition guard)
   - Find the broker with the lowest assignment count
   - Write the assignment and increment the counter
   - Return the chosen broker

Because Redis executes Lua scripts atomically (single-threaded), two simultaneous lookups for the same new hostname are **guaranteed to produce the same result**.

```
Process A ──┐
            ├──► Redis (Lua, atomic) ──► assigns rabbit-2, returns "rabbit-2"
Process B ──┘                           Process B sees A's result, returns "rabbit-2"
```

---

## Project Structure

```
.
├── docker-compose.yml   # Redis + 3 Python app instances
├── Dockerfile           # Python app image
├── app.py               # Shard resolver + demo loop
├── hostnames.txt        # 10 hostnames to randomly sample from
└── README.md
```

---

## Running the Demo

**Prerequisites:** Docker + Docker Compose

```bash
git clone <this-repo>
cd redis-shard-example
docker compose up --build
```

Each of the 3 Python instances picks a random hostname every 3 seconds and prints the resolved broker:

```
[instance-1] hostname=web-01               shard=rabbit-2
[instance-2] hostname=web-01               shard=rabbit-2
[instance-3] hostname=cache-node           shard=rabbit-1
[instance-1] hostname=cache-node           shard=rabbit-1
[instance-2] hostname=auth-service         shard=rabbit-3
```

The same hostname always resolves to the same broker, across all instances.

---

## Key Design Decisions

| Decision | Rationale |
|---|---|
| Lua script for assignment | Atomic execution in Redis — no distributed locks needed |
| Re-check inside Lua | Guards against the race between the fast-path `GET` and script execution |
| Assignment count (not live connections) | Simple and stable; swap for INCR/DECR on connect/disconnect if you need live load balancing |
| Redis as registry (not Redis Cluster) | This is app-level routing logic, not Redis data sharding |

---

## Customization

**Change the broker list** — edit `RABBIT_HOSTS` in `app.py`:
```python
RABBIT_HOSTS = ["rabbit-1", "rabbit-2", "rabbit-3"]
```

**Change the hostnames** — edit `hostnames.txt`, one hostname per line.

**Use live load instead of assignment count** — replace the static `INCR` with an application-managed counter that tracks active connections:
```python
# On connect
rdb.incr(f"shard:count:{broker}")
# On disconnect
rdb.decr(f"shard:count:{broker}")
```

---

## Dependencies

- Python 3.12
- [redis-py](https://github.com/redis/redis-py)
- Redis 7
- Docker / Docker Compose
