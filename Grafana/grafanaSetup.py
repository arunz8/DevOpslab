
import requests
import subprocess
import time
from pathlib import Path

# Prometheus configuration file
config_path = (
    Path(__file__).resolve().parent.parent
    / "Prometheus"
    / "prometheus.yml"
)

if not config_path.is_file():
    raise FileNotFoundError(config_path)

# Docker setup commands
docker_commands = [
    ["docker", "network", "create", "monitoring"],

    ["docker", "run", "-d",
     "--name", "prometheus",
     "--network", "monitoring",
     "-p", "127.0.0.1:9090:9090",
     "-v", f"{config_path.as_posix()}:/etc/prometheus/prometheus.yml:ro",
     "prom/prometheus"],

    ["docker", "run", "-d",
     "--name", "grafana",
     "--network", "monitoring",
     "-p", "127.0.0.1:3000:3000",
     "grafana/grafana"],

    ["docker", "run", "-d",
     "--name", "loki",
     "--network", "monitoring",
     "-p", "127.0.0.1:3100:3100",
     "grafana/loki:2.8.2"],

    ["docker", "run", "-d",
     "--name", "node_exporter",
     "--network", "monitoring",
     "-p", "127.0.0.1:9100:9100",
     "prom/node-exporter"]
]

print("Starting Docker containers...")

for cmd in docker_commands:
    subprocess.run(cmd, check=True)

# Grafana API details
grafana_url = "http://localhost:3000"
auth = ("admin", "admin")

# Wait until services are ready
def wait_for_service(url):
    for attempt in range(90):
        try:
            response = requests.get(url, timeout=3)
            if response.status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(2)

    raise RuntimeError("Service not ready: " + url)

print("Waiting for Grafana and Loki...")

wait_for_service(grafana_url + "/api/health")
wait_for_service("http://localhost:3100/ready")

# Step 1: Add Prometheus data source
prometheus_ds = {
    "name": "Prometheus",
    "uid": "prometheus",
    "type": "prometheus",
    "url": "http://prometheus:9090",
    "access": "proxy",
    "isDefault": True
}

response = requests.post(
    grafana_url + "/api/datasources",
    auth=auth,
    json=prometheus_ds
)
response.raise_for_status()
print("Prometheus data source:", response.status_code)

# Step 2: Add Loki data source
loki_ds = {
    "name": "Loki",
    "uid": "loki",
    "type": "loki",
    "url": "http://loki:3100",
    "access": "proxy"
}

response = requests.post(
    grafana_url + "/api/datasources",
    auth=auth,
    json=loki_ds
)
response.raise_for_status()
print("Loki data source:", response.status_code)

# Step 3: Create dashboard panels
dashboard = {
    "dashboard": {
        "id": None,
        "uid": "monitoring-lab",
        "title": "Monitoring Lab Dashboard",
        "refresh": "10s",
        "schemaVersion": 39,
        "time": {
            "from": "now-15m",
            "to": "now"
        },
        "panels": [
            {
                "id": 1,
                "title": "CPU Usage (%)",
                "type": "timeseries",
                "datasource": {
                    "type": "prometheus",
                    "uid": "prometheus"
                },
                "targets": [{
                    "refId": "A",
                    "expr": '100 * (1 - avg(rate(node_cpu_seconds_total{mode="idle"}[1m])))'
                }],
                "gridPos": {
                    "x": 0, "y": 0,
                    "w": 12, "h": 8
                }
            },
            {
                "id": 2,
                "title": "Memory Usage (%)",
                "type": "timeseries",
                "datasource": {
                    "type": "prometheus",
                    "uid": "prometheus"
                },
                "targets": [{
                    "refId": "A",
                    "expr": "100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)"
                }],
                "gridPos": {
                    "x": 12, "y": 0,
                    "w": 12, "h": 8
                }
            },
            {
                "id": 3,
                "title": "Disk I/O",
                "type": "timeseries",
                "datasource": {
                    "type": "prometheus",
                    "uid": "prometheus"
                },
                "targets": [{
                    "refId": "A",
                    "expr": "rate(node_disk_io_time_seconds_total[1m])"
                }],
                "gridPos": {
                    "x": 0, "y": 8,
                    "w": 12, "h": 8
                }
            },
            {
                "id": 4,
                "title": "Application Errors",
                "type": "logs",
                "datasource": {
                    "type": "loki",
                    "uid": "loki"
                },
                "targets": [{
                    "refId": "A",
                    "expr": '{app="myapp"} |= "ERROR"'
                }],
                "gridPos": {
                    "x": 12, "y": 8,
                    "w": 12, "h": 8
                }
            }
        ]
    },
    "overwrite": True
}

response = requests.post(
    grafana_url + "/api/dashboards/db",
    auth=auth,
    json=dashboard
)

response.raise_for_status()

print("Dashboard created:", response.status_code)
print(response.text)

# Step 4: Send sample application logs to Loki
messages = [
    "INFO Application started successfully",
    "INFO User login successful",
    "ERROR Database connection failed",
    "ERROR API request timeout",
    "WARNING High memory utilization",
    "ERROR Internal server error"
]

for message in messages:
    payload = {
        "streams": [{
            "stream": {
                "app": "myapp"
            },
            "values": [
                [str(time.time_ns()), message]
            ]
        }]
    }

    response = requests.post(
        "http://localhost:3100/loki/api/v1/push",
        json=payload
    )
    response.raise_for_status()
    time.sleep(1)

print("Sample application logs sent successfully.")

print("\nMonitoring setup completed!")
print("Grafana: http://localhost:3000")
print("Prometheus: http://localhost:9090")
print("Loki: http://localhost:3100")
print("Node Exporter: http://localhost:9100")
