FROM python:3.12-slim
WORKDIR /app
RUN pip install redis --break-system-packages
COPY app.py .
COPY hostnames.txt .
CMD ["python", "app.py"]
