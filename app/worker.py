import os
import time

from redis import Redis, ResponseError

broker = Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"), decode_responses=True)
try:
    broker.xgroup_create("orders", "packers", "0", mkstream=True)
except ResponseError as exc:
    if "BUSYGROUP" not in str(exc):
        raise

while True:
    streams = broker.xreadgroup("packers", "worker-1", {"orders": ">"}, count=1, block=1000)
    for _, messages in streams:
        for message_id, payload in messages:
            key = "job:" + payload["id"]
            broker.hset(key, "status", "processing")
            time.sleep(4)
            broker.hset(key, "status", "completed")
            broker.xack("orders", "packers", message_id)
