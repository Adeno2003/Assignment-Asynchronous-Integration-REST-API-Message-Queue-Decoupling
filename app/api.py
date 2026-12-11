import os
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from redis import Redis

api = FastAPI()
broker = Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"), decode_responses=True)


class Order(BaseModel):
    roast: Literal["light", "medium", "dark"]
    bags: int = Field(ge=1, le=20)


@api.post("/api/jobs", status_code=202)
def submit(order: Order):
    job_id = str(uuid4())
    broker.hset(f"job:{job_id}", mapping={"status": "queued"})
    broker.xadd("orders", {"id": job_id, "order": order.model_dump_json()})
    return {"id": job_id, "status": "queued"}


@api.get("/api/jobs/{job_id}")
def status(job_id: str):
    job = broker.hgetall(f"job:{job_id}")
    if not job:
        raise HTTPException(404, "Order not found")
    return job
