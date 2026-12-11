import logging
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from redis.exceptions import ConnectionError, TimeoutError

from app.common import STREAM, Order, connect, job_key

api = FastAPI(title="Coffee Packing Desk")
broker = connect()
log = logging.getLogger("uvicorn.error")
assets = Path(__file__).with_name("static")
api.mount("/assets", StaticFiles(directory=assets), name="assets")


@api.exception_handler(ConnectionError)
@api.exception_handler(TimeoutError)
def unavailable(request: Request, error: Exception):
    log.warning("Redis unavailable on %s", request.url.path)
    return JSONResponse({"detail": "Queue unavailable. Try again shortly."}, status_code=503)


@api.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(assets / "index.html")


@api.post("/api/jobs", status_code=202)
def submit(order: Order, response: Response):
    job_id = str(uuid4())
    # One Redis transaction makes the status record and the message visible together.
    with broker.pipeline(transaction=True) as tx:
        tx.hset(job_key(job_id), mapping={"status": "queued", "order": order.model_dump_json()})
        tx.xadd(STREAM, {"id": job_id})
        _, message_id = tx.execute()
    log.info("PUBLISH job=%s message=%s", job_id, message_id)
    location = f"/api/jobs/{job_id}"
    response.headers["Location"] = location
    return {"id": job_id, "status": "queued", "status_url": location}


@api.get("/api/jobs/{job_id}")
def status(job_id: UUID, response: Response):
    job = broker.hgetall(job_key(str(job_id)))
    if not job:
        raise HTTPException(404, "Order not found")
    response.headers["Cache-Control"] = "no-store"
    result = {"id": str(job_id), "status": job["status"]}
    for field in ("slip", "error"):
        if field in job:
            result[field] = job[field]
    return result
