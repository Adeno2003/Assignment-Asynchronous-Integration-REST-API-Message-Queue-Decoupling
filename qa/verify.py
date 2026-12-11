"""End-to-end checks in a fresh, temporary Redis instance. See README for commands."""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import redis

ROOT = Path(__file__).resolve().parents[1]
GROUP = "packers"


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for(check, timeout=18):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        time.sleep(.08)
    raise AssertionError(f"Timed out waiting for {check}")


def stop(process):
    if process.poll() is None:
        process.kill()
    process.wait(timeout=5)


class Stack:
    def __init__(self, folder, cleanup):
        self.cleanup = cleanup
        self.folder = folder
        self.port, self.web_port = free_port(), free_port()
        while self.web_port == self.port:
            self.web_port = free_port()
        self.url = f"http://127.0.0.1:{self.web_port}"
        self.env = dict(os.environ, REDIS_URL=f"redis://127.0.0.1:{self.port}/0", PYTHONUNBUFFERED="1")
        self.db = redis.Redis(port=self.port, decode_responses=True)
        self.start_redis()
        self.start("api", [sys.executable, "-m", "uvicorn", "app.api:api", "--port", str(self.web_port)])
        def api_ready():
            try:
                with urlopen(self.url, timeout=1) as res:
                    return res.status == 200
            except URLError:
                return False
        wait_for(api_ready)

    def start(self, name, command):
        log = self.cleanup.enter_context(open(self.folder / (name + ".log"), "a"))
        process = subprocess.Popen(command, cwd=ROOT, env=self.env, stdout=log, stderr=log)
        self.cleanup.callback(stop, process)
        return process

    def start_redis(self):
        self.server = self.start("redis", [
            os.environ.get("REDIS_SERVER", "redis-server"), "--bind", "127.0.0.1",
            "--port", str(self.port), "--dir", str(self.folder),
            "--appendonly", "yes", "--appendfsync", "always", "--save", "",
        ])
        def ready():
            try:
                return self.db.ping()
            except redis.ConnectionError:
                return False
        wait_for(ready)

    def worker(self, code=None):
        cmd = ["-c", code] if code else ["-m", "app.worker"]
        return self.start("worker", [sys.executable, *cmd])

    def http(self, path, data=None):
        body = None if data is None else json.dumps(data).encode()
        request = Request(self.url + path, body, {"Content-Type": "application/json"})
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.status, response.headers, json.load(response)

    def order(self):
        status, headers, job = self.http("/api/jobs", {"roast": "dark", "bags": 2})
        assert status == 202 and job["status"] == "queued"
        assert headers["Location"] == job["status_url"] == "/api/jobs/" + job["id"]
        return job["id"]

    def state(self, job):
        code, _, body = self.http("/api/jobs/" + job)
        assert code == 200
        return body["status"]

    def done(self, jobs, timeout=24):
        wait_for(lambda: all(self.state(j) == "completed" for j in jobs), timeout)
        assert all(self.db.hget("packing-slips", j) for j in jobs)

    def drained(self):
        return self.db.xpending("orders", GROUP)["pending"] == 0 and self.db.xinfo_groups("orders")[0]["lag"] == 0


def messaging(s):
    assert s.http("/api/jobs", {"roast": "dark", "bags": 0})[0] == 422
    assert s.http("/api/jobs/00000000-0000-0000-0000-000000000000")[0] == 404
    start = time.perf_counter()
    one = s.order()
    latency = (time.perf_counter() - start) * 1000
    assert latency < 100 and s.state(one) == "queued", latency
    worker = s.worker()
    wait_for(lambda: s.state(one) == "processing")
    s.done([one])
    print(f"PASS HTTP 202 in {latency:.1f} ms; queued -> processing -> completed in {time.perf_counter()-start:.2f} s; validation 422 and lookup 404.")

    stop(worker)
    start = time.perf_counter()
    burst = [s.order() for _ in range(5)]
    burst_time = (time.perf_counter() - start) * 1000
    assert len(set(burst)) == 5 and s.db.xinfo_groups("orders")[0]["lag"] == 5
    worker = s.worker()
    lags = [5]
    while lags[-1] and time.perf_counter() - start < 27:
        states = [s.state(job) for job in burst]
        assert states.count("processing") <= 1
        lag = s.db.xinfo_groups("orders")[0]["lag"]
        if lag != lags[-1]:
            lags.append(lag)
        time.sleep(.1)
    s.done(burst)
    assert lags == [5, 4, 3, 2, 1, 0] and s.drained(), lags
    print(f"PASS five POSTs in {burst_time:.1f} ms; broker lag {lags}; five unique completed orders.")

    victim = s.order()
    wait_for(lambda: s.state(victim) == "processing")
    stop(worker)
    pending = s.db.xpending_range("orders", GROUP, "-", "+", 1)[0]["message_id"]
    extra = [s.order(), s.order()]
    assert all(s.state(j) == "queued" for j in extra)
    assert s.db.xinfo_groups("orders")[0]["lag"] == 2
    worker = s.worker()
    s.done([victim, *extra])
    assert s.drained() and ("RECLAIM message=" + pending) in (s.folder / "worker.log").read_text()
    print("PASS hard kill with one unacknowledged; two more accepted offline; three completed; pending=0, lag=0.")

    slip = s.db.hget("packing-slips", victim)
    count = s.db.hlen("packing-slips")
    s.db.xadd("orders", {"id": victim})
    wait_for(s.drained)
    assert s.db.hget("packing-slips", victim) == slip and s.db.hlen("packing-slips") == count
    assert "ACK duplicate" in (s.folder / "worker.log").read_text()
    bad = s.db.xadd("orders", {"invalid": "missing order id"})
    wait_for(lambda: s.db.xlen("orders:dead") == 1 and s.drained())
    assert s.db.xrange("orders:dead")[0][1]["source"] == bad
    print("PASS duplicate ACK with unchanged packing slip; malformed message isolated in DLQ.")

    stop(worker)
    # Replace only the packing step in a test worker. API and broker stay unmodified.
    retry_job, fail_job = s.order(), s.order()
    worker = s.worker(f"""
import app.worker as w
import logging
logging.basicConfig(level=logging.INFO)
original_pack = w.pack
def flaky(job, order):
    if job == '{fail_job}' or (job == '{retry_job}' and not w.connect().hget(w.job_key(job), 'failures')):
        raise OSError('temporary packing station failure')
    return original_pack(job, order)
w.pack = flaky
w.Worker(w.connect()).run()
""")
    s.done([retry_job], timeout=25)
    wait_for(lambda: s.state(fail_job) == "failed", timeout=25)
    assert s.db.hget("job:" + retry_job, "failures") == "1"
    assert s.db.hget("job:" + fail_job, "failures") == "3"
    assert s.db.xlen("orders:dead") == 2 and s.drained()
    print("PASS transient failure retried once; repeated failure dead-lettered on attempt 3.")

    stop(worker)
    saved = s.order()
    stop(s.server)
    assert s.http("/api/jobs/" + saved)[0] == 503
    s.start_redis()
    assert s.state(saved) == "queued" and s.db.hget("packing-slips", victim) == slip
    s.worker()
    s.done([saved])
    assert s.drained()
    logs = (s.folder / "worker.log").read_text()
    assert all(mark in logs for mark in ("PROCESS", "ACK completed", "NACK pending", "DLQ + ACK"))
    assert "PUBLISH" in (s.folder / "api.log").read_text()
    print("PASS Redis hard restart with AOF; queued job recovered; previous slip retained; publish/consume/ACK logs verified.")


def browser(s):
    from playwright.sync_api import sync_playwright
    s.worker()
    with sync_playwright() as pw:
        chrome = os.getenv("CHROMIUM")
        page = pw.chromium.launch(executable_path=chrome).new_page(viewport={"width": 1280, "height": 850})
        errors, posts, gets = [], [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        def observe(response):
            if "/api/jobs" in response.url:
                (posts if response.request.method == "POST" else gets).append(response.status)
        page.on("response", observe)
        page.goto(s.url)
        page.get_by_role("button", name="Submit order", exact=True).click()
        page.locator('[data-state="processing"]').wait_for()
        assert page.get_by_role("button", name="Submit order", exact=True).is_enabled()
        page.locator('[data-state="completed"]').wait_for(timeout=10000)
        page.get_by_role("button", name="Submit 5 orders").click()
        page.wait_for_function("document.querySelectorAll('#jobs li').length === 6")
        page.reload()
        page.wait_for_function("document.querySelectorAll('[data-state=completed]').length === 6", timeout=32000)
        assert posts == [202] * 6 and gets and set(gets) == {200} and not errors, (posts, gets, errors)
        print(f"PASS Chromium dashboard; six POST 202s, {len(gets)} GET 200s, six completed after reload, zero browser errors.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", action="store_true", help="run live dashboard checks instead of broker tests")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp, ExitStack() as cleanup:
        folder = Path(temp)
        try:
            stack = Stack(folder, cleanup)
            (browser if args.browser else messaging)(stack)
        except BaseException:
            for path in folder.glob("*.log"):
                print(path.name, path.read_text()[-2200:], file=sys.stderr)
            raise
