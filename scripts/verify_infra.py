"""Task 1.1 milestone: verify all 4 infra services reachable from Python."""
import sys
import urllib.request

PASS = []
FAIL = []


def check(name, fn):
    try:
        fn()
        print(f"  OK  {name}")
        PASS.append(name)
    except Exception as e:
        print(f"  FAIL {name}: {e}")
        FAIL.append(name)


def _postgres():
    import psycopg2
    c = psycopg2.connect(host="localhost", port=5432, dbname="platform",
                         user="finsa", password="finsa123", connect_timeout=5)
    c.close()


def _clickhouse():
    # HTTP stays :8123; native TCP remapped to :19000 (host :9000 owned by Zscaler)
    resp = urllib.request.urlopen("http://localhost:8123/ping", timeout=5)
    body = resp.read().strip()
    assert body == b"Ok.", f"unexpected: {body}"


def _redis():
    import redis
    r = redis.Redis(host="localhost", port=6379, socket_connect_timeout=5)
    assert r.ping(), "ping returned False"


def _redpanda():
    from kafka import KafkaProducer
    p = KafkaProducer(bootstrap_servers="localhost:19092",
                      request_timeout_ms=5000)
    p.close()


print("Verifying infra (Task 1.1)...")
check("PostgreSQL  :5432", _postgres)
check("ClickHouse  :8123", _clickhouse)
check("Redis       :6379", _redis)
check("Redpanda    :19092", _redpanda)

print()
if FAIL:
    print(f"FAILED: {', '.join(FAIL)}")
    print("Required packages: pip install psycopg2-binary redis kafka-python")
    sys.exit(1)
print(f"All {len(PASS)} services reachable. Task 1.1 milestone PASS.")
