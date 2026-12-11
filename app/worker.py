import json
import logging
import time
from uuid import UUID, uuid4

from pydantic import ValidationError
from redis.exceptions import ConnectionError, ResponseError, TimeoutError

from app.common import DEAD, GROUP, SLIPS, STREAM, Order, connect, job_key

WORK_SECONDS = 4
CLAIM_IDLE_MS = 6500
MAX_FAILURES = 3
log = logging.getLogger("packer")

# Every transition checks current ownership. A paused worker that loses its lease
# cannot settle another worker's delivery. The message and the order are distinct:
# duplicate stream entries may refer to one order.
TRANSITION = """
local stream, job, dead, slips = KEYS[1], KEYS[2], KEYS[3], KEYS[4]
local group, entry, owner, action, id, detail = unpack(ARGV, 1, 6)
local pending = redis.call('XPENDING', stream, group, entry, entry, 1)
if #pending == 0 or pending[1][2] ~= owner then return 'STALE' end
local function ack()
    redis.call('XACK', stream, group, entry)
end
local status = redis.call('HGET', job, 'status')
if status == 'completed' or status == 'failed' then
    ack()
    return 'ACK duplicate'
end
if action == 'retry' then
    local failures = redis.call('HINCRBY', job, 'failures', 1)
    if failures < tonumber(ARGV[7]) then
        redis.call('HSET', job, 'status', 'queued')
        return 'NACK pending'
    end
    action = 'dead'
end
if action == 'dead' or not status then
    if not status and action ~= 'dead' then detail = 'Unknown order ID' end
    redis.call('XADD', dead, '*', 'source', entry, 'payload', ARGV[8], 'reason', detail)
    if status then redis.call('HSET', job, 'status', 'failed', 'error', detail) end
    ack()
    return 'DLQ + ACK'
end
if action == 'start' then
    redis.call('HSET', job, 'status', 'processing')
    return 'PROCESS'
end
redis.call('HSETNX', slips, id, detail)
redis.call('HSET', job, 'status', 'completed', 'slip', redis.call('HGET', slips, id))
ack()
return 'ACK completed'
"""


def pack(job_id, order):
    time.sleep(WORK_SECONDS)
    return f"PK-{job_id} | {order.bags} bag(s) | {order.roast} roast"


class Worker:
    def __init__(self, broker):
        self.broker = broker
        self.owner = str(uuid4())
        self.transition = broker.register_script(TRANSITION)
        self.cursor = "0-0"

    def ensure_group(self):
        try:
            self.broker.xgroup_create(STREAM, GROUP, "0", mkstream=True)
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def next_message(self):
        self.cursor, claimed, _ = self.broker.xautoclaim(
            STREAM, GROUP, self.owner, CLAIM_IDLE_MS, self.cursor, count=1
        )
        if claimed:
            log.info("RECLAIM message=%s", claimed[0][0])
            return claimed[0]
        result = self.broker.xreadgroup(GROUP, self.owner, {STREAM: ">"}, count=1, block=500)
        if result:
            return result[0][1][0]
        return None

    def handle(self, entry, payload):
        raw_id = payload.get("id", "")
        try:
            job_id = str(UUID(raw_id))
        except ValueError:
            job_id = ""

        def move(action, detail=""):
            outcome = self.transition(
                keys=[STREAM, job_key(job_id), DEAD, SLIPS],
                args=[GROUP, entry, self.owner, action, job_id, detail, MAX_FAILURES, json.dumps(payload)],
            )
            log.info("%s job=%s message=%s", outcome, job_id or "(invalid)", entry)
            return outcome

        if not job_id:
            move("dead", "Missing or invalid order ID")
            return
        if move("start") != "PROCESS":
            return
        try:
            order = Order.model_validate_json(self.broker.hget(job_key(job_id), "order") or "null")
            slip = pack(job_id, order)
        except ValidationError:
            move("dead", "Invalid stored order")
        except OSError as exc:
            move("retry", f"Packing failed: {type(exc).__name__}")
        else:
            move("complete", slip)

    def run(self):
        while True:
            try:
                self.ensure_group()
                while True:
                    message = self.next_message()
                    if message:
                        self.handle(*message)
            except (ConnectionError, TimeoutError):
                log.warning("Redis connection interrupted; reconnecting")
                time.sleep(1)
            except ResponseError as exc:
                if "NOGROUP" not in str(exc):
                    raise


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    Worker(connect()).run()
