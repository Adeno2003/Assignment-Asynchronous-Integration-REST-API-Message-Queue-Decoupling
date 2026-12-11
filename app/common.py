import os
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from redis import Redis

STREAM = "orders"
GROUP = "packers"
DEAD = "orders:dead"
SLIPS = "packing-slips"


class Order(BaseModel):
    model_config = ConfigDict(extra="forbid")
    roast: Literal["light", "medium", "dark"]
    bags: int = Field(strict=True, ge=1, le=20)


def connect():
    return Redis.from_url(
        os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        decode_responses=True, socket_connect_timeout=2, socket_timeout=3,
    )


def job_key(job_id):
    return f"job:{job_id}"
