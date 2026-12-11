# Coffee packing desk

Place a coffee order and get a tracking ID immediately. A separate worker takes four seconds to pack each order. The browser shows the order moving from **queued** to **processing** to **completed**, then displays the packing slip. The API can accept more orders while the worker is offline.

[Recording guide and Canvas submission template](docs/recording-guide.md) · [AI prompt log](docs/ai-prompt-log.md) · [Automated QA checks](qa/verify.py)

## Run the project

Install Git and Docker Desktop with Docker Compose. Start Docker Desktop, then run these commands in PowerShell, Terminal or Bash.

```sh
git clone https://github.com/Adeno2003/Assignment-Asynchronous-Integration-REST-API-Message-Queue-Decoupling.git
cd Assignment-Asynchronous-Integration-REST-API-Message-Queue-Decoupling
docker compose up --build -d
docker compose ps
```

Open **http://localhost:8000**. Choose a roast and 1–20 bags, then click **Submit order**. The form shows the HTTP response code and time. **Submit 5 orders** creates a burst. To watch messages move between services, run `docker compose logs -f api worker`. Press Ctrl+C to leave the log view. [Interactive API docs](http://localhost:8000/docs)

To start the services separately, run `docker compose up -d redis`, then `docker compose up --build -d api worker`. To stop the demo, run `docker compose down`. The named Redis volume keeps the queue, job records and slips for the next run.

### Submit and poll from PowerShell

```powershell
$body = @{ roast = "medium"; bags = 2 } | ConvertTo-Json
$accepted = Invoke-WebRequest -UseBasicParsing -Method Post -Uri http://localhost:8000/api/jobs -ContentType "application/json" -Body $body
$accepted.StatusCode
$job = $accepted.Content | ConvertFrom-Json
$job
do {
    $state = Invoke-RestMethod ("http://localhost:8000" + $job.status_url)
    $state
    if ($state.status -in @("completed", "failed")) { break }
    Start-Sleep -Milliseconds 500
} while ($true)
```

On macOS or Linux, submit with the first command below. Copy the `Location` path from the response into the GET command and run the GET again after four seconds.

```sh
curl -i -H 'Content-Type: application/json' -d '{"roast":"medium","bags":2}' http://localhost:8000/api/jobs
curl -i http://localhost:8000/api/jobs/REPLACE_WITH_RETURNED_ID
```

| Request | Result |
| --- | --- |
| `POST /api/jobs` | Accepts `roast` (light, medium or dark) and `bags` (integer 1–20). Returns **202**, a unique ID and a polling URL in both the body and the `Location` header. |
| `GET /api/jobs/{id}` | Returns **200** with the current state. A completed job includes its packing slip. A failed job includes an error. |
| Invalid input or unknown job | **422** for invalid fields or a malformed ID. **404** for a valid ID with no job record. A broker connection outage produces **503**. |

## Architecture and data flow

```mermaid
flowchart TD
    Client["Browser dashboard"] -->|"Submit order or poll by ID"| API["FastAPI producer"]
    API -->|"Publish order ID"| Queue["Redis Stream: orders"]
    API -->|"Save queued status or read current status"| Store["Redis job records and packing slips"]
    Queue -->|"Deliver or reclaim"| Worker["Packing worker"]
    Worker -->|"Save status and one slip per order"| Store
    Worker -->|"Acknowledge delivery"| Queue
    Worker -->|"Isolate invalid or repeatedly failing work"| DLQ["Redis Stream: orders:dead"]
```

1. The API validates the order. One Redis transaction saves the order and appends its ID to the stream. The API returns **202** once Redis confirms the transaction.
2. One worker reads one message at a time through the `packers` consumer group. It marks the order as processing and simulates four seconds of packing. The browser polls every half-second.
3. A Redis script verifies delivery ownership, saves one slip keyed by order ID, marks the job complete and sends `XACK` in one atomic operation. A duplicate delivery returns the original result.
4. If the worker dies, its delivery stays pending. A replacement reclaims it after 6.5 seconds of inactivity. For a temporary packing error, the worker leaves the entry pending for retry, the Redis Streams equivalent of a negative acknowledgment. A third failure sends the entry to the dead-letter queue. A malformed message goes there immediately. Moving the failed entry and acknowledging its original delivery happen together.

Redis runs as a separate service with append-only persistence, `appendfsync always` and a named Docker volume. The queue and status store share that Redis instance. Taking the worker down leaves the API available. Taking Redis down temporarily prevents new submissions. This local demo retains message history so it can be inspected during the recording.

## AI disclosure and audit

ChatGPT (Codex) generated the initial draft, ran the crash experiment and implemented the corrections. The attached assignment contained the generation prompt. The student's exact follow-up was “do this assignment for me.” The [prompt appendix](docs/ai-prompt-log.md) includes the supplied sample prompt in full.

| Check | Initial draft | Final implementation |
| --- | --- | --- |
| Real queue and immediate response | Used an external Redis Stream. The POST returned 202 after adding a message. The four-second delay ran in a separate process. | Kept the split. Combined the initial job record and publish in a Redis transaction to close the gap between the two writes. |
| ACK and worker crash | The worker acknowledged successful work, but only read new messages with `>`. After a hard kill, the replacement left the interrupted order in `processing`. Five seconds later Redis still reported **one pending delivery**. | Added `XAUTOCLAIM` for idle deliveries. Repeated the kill and verified that all three affected orders completed, including two submitted while the worker was down. |
| Duplicate delivery and bad data | Lacked a result keyed by order ID, a bounded retry path and a dead-letter queue. | Added one packing slip per order ID, atomic completion and ACK, delivery ownership checks, bounded retries and a dead-letter stream. |
| Broker durability | Configured append-only writes and a persistent volume. | Retained those settings and tested a hard Redis restart. The queued job and an earlier packing slip survived. |

[Initial worker at the draft commit](https://github.com/Adeno2003/Assignment-Asynchronous-Integration-REST-API-Message-Queue-Decoupling/blob/378186f583131f4cdc4a4b5e1fe23c5bc1f43f91/app/worker.py) · [Final worker](app/worker.py) · [Final producer](app/api.py)

## QA results

The completed checks below ran against a real Redis 7.2.17 server with append-only writes, the FastAPI server and separate worker processes. Browser results came from Chrome for Testing. Timings are individual local measurements and will vary by machine.

| Check | Observed result |
| --- | --- |
| Immediate response and polling | **PASS.** POST returned 202 in **1.8 ms**. The same order moved through queued, processing and completed in **4.24 seconds**. |
| Burst buffering | **PASS.** Five POSTs returned five unique IDs in **6.8 ms total**. Redis group lag fell from **5 → 4 → 3 → 2 → 1 → 0**. All five orders completed. |
| Worker killed mid-order | **PASS.** One delivery was pending at the kill. Two more orders were accepted offline. The replacement reclaimed the original, completed all three and left **0 pending, 0 lag**. |
| Network and log health | **PASS.** The dashboard generated **6 POST 202s** and **134 polling GET 200s**, completed six orders across a page reload and reported zero browser errors. API and worker logs showed publish, process and ACK events. |
| Redelivery and poison messages | **PASS.** A repeated job ID kept the same single slip. A malformed stream entry moved to the DLQ. A temporary packing error recovered after one retry. A persistent error moved to the DLQ on its third failure. |
| Durability and invalid requests | **PASS.** A hard Redis restart preserved an unprocessed order and an earlier slip. Invalid quantity returned 422, an unknown ID returned 404, and an unavailable status store returned 503. |

### See the evidence live in Docker

Start with the worker running. Click **Submit 5 orders** and run the first command while orders are packing. Group `lag` counts undelivered entries. `XPENDING` counts entries already delivered and awaiting ACK. Stream length includes message history, even after an ACK.

```sh
docker compose exec -T redis redis-cli XINFO GROUPS orders
docker compose exec -T redis redis-cli XPENDING orders packers
```

For the crash test, wait for the burst to finish. Submit a fresh order. As soon as its status reads **processing**, run the first command below. Inspect the pending entry, submit **two more orders** in the dashboard, and only then run the restart command.

```sh
docker compose kill -s SIGKILL worker
docker compose exec -T redis redis-cli XPENDING orders packers
```

```sh
docker compose up -d worker
docker compose logs -f worker
```

Watch for `RECLAIM` and `ACK completed`. After all three jobs finish, press Ctrl+C and repeat the pending check. In the browser, open **F12 → Network → Fetch/XHR** to see the POST 202 and polling GET 200 responses.

### Re-run the automated suite

The test runner starts its own Redis server, API and workers on unused local ports with temporary storage. Use Linux, macOS or WSL with Python 3.12 and `redis-server` 7.2 on PATH. Each test run starts fresh. The demo running under Docker uses a separate queue.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python qa/verify.py
python -m pip install playwright
python -m playwright install chromium
python qa/verify.py --browser
```

A GitHub Actions smoke test also builds the Compose stack, submits a two-bag order through HTTP and checks its completed slip. [Docker smoke test definition](.github/workflows/compose.yml)
