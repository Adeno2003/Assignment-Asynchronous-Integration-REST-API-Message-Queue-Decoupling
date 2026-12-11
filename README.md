# Coffee Packing Desk

When I order two bags of coffee, I want to know right away that the shop got my order. This project gives me a tracking number as soon as the order is saved. A separate worker takes about four seconds to pack the coffee. While it works, the desk can take the next order.

[My video script and Canvas template](docs/recording-guide.md) · [Prompt log](docs/ai-prompt-log.md) · [Test code](qa/verify.py)

## Run the project

Start Docker Desktop. With Git and Docker Compose installed, run these commands in PowerShell or a terminal.

```sh
git clone https://github.com/Adeno2003/Assignment-Asynchronous-Integration-REST-API-Message-Queue-Decoupling.git
cd Assignment-Asynchronous-Integration-REST-API-Message-Queue-Decoupling
docker compose up --build -d
docker compose ps
```

Open **http://localhost:8000**, pick a roast and a number of bags, and click **Submit order**. Try **Submit 5 orders** to see a line form. I watch the API and worker in a second terminal with `docker compose logs -f api worker`. Ctrl+C closes the log view. [API docs](http://localhost:8000/docs)

To start one part at a time, use `docker compose up -d redis` and then `docker compose up --build -d api worker`. When I’m done, I use `docker compose down`. Docker keeps the orders and slips in a named volume for the next run.

### Submit and poll from PowerShell

This example orders two bags of medium roast. It prints the number the server sends back, then checks the same order every half second until it finishes or fails.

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

On macOS or Linux, use the first command to place an order. Take the ID from the response and use it in the second command. Run that command again after a few seconds to see what changed.

```sh
curl -i -H 'Content-Type: application/json' -d '{"roast":"medium","bags":2}' http://localhost:8000/api/jobs
curl -i http://localhost:8000/api/jobs/REPLACE_WITH_RETURNED_ID
```

| What I do | What the answer means |
| --- | --- |
| Send `POST /api/jobs` with a light, medium or dark roast and 1–20 bags | **202 Accepted** means Redis has saved my order. I get an ID and a status link in the response. The same link is in the `Location` header. |
| Open `GET /api/jobs/{id}` | **200 OK** means the lookup worked. The status says **queued** (waiting), **processing** (packing), **completed** (slip ready), or **failed** (there’s an error to read). |
| Enter a bad quantity or look up the wrong ID | **422** means the input or ID format is invalid. **404** means the ID looks valid but there’s no order with that ID. **503** means the app can’t reach Redis. |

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

The API takes my order and does two things together in Redis. It saves the order details and puts the ID in the `orders` stream. That stream is the line of orders waiting for a worker. As soon as Redis confirms the save, the API sends back **202**. The packing happens in the background. This is what *asynchronous* means in my project.

The worker takes one order at a time. When it finishes, Redis checks that the worker still owns the delivery. In one step it saves the packing slip, marks the order complete and records the worker’s acknowledgment (`XACK`). Each order ID gets one slip, even if Redis delivers the order again.

If the worker stops halfway through, Redis keeps the delivery pending. After it has been idle for 6.5 seconds, a worker can pick it up again. A temporary packing error also leaves the order pending for another try. After three packing failures, the message goes to `orders:dead`. That’s the dead-letter queue, where I can look at failed messages. A message with invalid data goes there right away.

Redis keeps the order history on disk using an append-only file, `appendfsync always`, and a Docker volume. If the worker stops, the API can keep accepting orders. If Redis itself is offline, the API returns **503** until it can save orders again.

## AI disclosure and audit

I used ChatGPT (Codex) to generate the draft, test what happened when the worker stopped, and fix the code. My original request and the assignment prompt are in the [prompt log](docs/ai-prompt-log.md).

The first draft already used a real queue. The four-second packing step ran in a separate worker. The problem showed up when that worker stopped after picking up an order. Five seconds after a replacement started, the order still said **processing**. Redis had the order, but the worker only asked for new ones.

The fix was to check for unfinished deliveries with `XAUTOCLAIM`. The final version also saves the order and queues its ID together, retries a temporary failure, and saves only one slip for each ID. In the repeat test, the interrupted order and the two orders placed while the worker was down all finished.

[First worker](https://github.com/Adeno2003/Assignment-Asynchronous-Integration-REST-API-Message-Queue-Decoupling/blob/378186f583131f4cdc4a4b5e1fe23c5bc1f43f91/app/worker.py) · [Current worker](app/worker.py) · [Code that takes the orders](app/api.py)

## QA results

These results came from the project’s recorded test run with Redis 7.2.17, the API, a separate worker, and Chrome for Testing. The times below are from that run. The dashboard shows the time for each new order.

| Test | What happened |
| --- | --- |
| One order | The API answered in **1.8 ms**. The order went from queued to processing to completed in **4.24 seconds**. |
| Five orders together | All five got different IDs in **6.8 ms total**. The line went from 5 waiting orders down to 0, and all five had slips. |
| Stop the worker during packing | One order was in progress. Two more were accepted while the worker was down. After the restart, all three finished. Redis showed **0 pending** and **0 waiting**. |
| Use the dashboard | The browser saw six **202** responses for new orders and 134 **200** responses for status checks. All six orders finished, including after a page refresh, with zero browser errors. The service logs showed the orders going in, getting picked up, and being acknowledged. |
| Try a delivery twice or send bad data | A repeated order ID kept its original slip. Invalid data went to the dead-letter queue. One temporary failure recovered on retry, and a repeated packing error went to the dead-letter queue on the third failure. |
| Restart Redis and check errors | A queued order and an earlier slip survived a hard Redis restart. A bad quantity returned **422**, an unknown ID returned **404**, and checking status while Redis was down returned **503**. |

### See the evidence live in Docker

Click **Submit 5 orders**. While they’re packing, run the following commands. In the first result, `lag` means orders the worker hasn’t picked up. In the second, **pending** means the worker picked up an order and Redis is waiting for confirmation. The full stream includes old orders too.

```sh
docker compose exec -T redis redis-cli XINFO GROUPS orders
docker compose exec -T redis redis-cli XPENDING orders packers
```

For the crash test, let the five orders finish. Submit one fresh order. When it says **processing**, stop the worker and check what it left pending.

```sh
docker compose kill -s SIGKILL worker
docker compose exec -T redis redis-cli XPENDING orders packers
```

Click **Submit order** twice while the worker is down. Keep the three IDs in view, then restart the worker.

```sh
docker compose up -d worker
docker compose logs -f worker
```

Look for `RECLAIM` when the worker picks up the interrupted order and `ACK completed` when it finishes. Press Ctrl+C to leave the log view and run the pending check again. To see the browser responses, open **F12 → Network → Fetch/XHR** before submitting an order.

### Re-run the automated suite

The tests start a fresh API, Redis server and worker on local ports with temporary storage. On Linux, macOS or WSL, use Python 3.12 and have `redis-server` 7.2 on your PATH.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python qa/verify.py
python -m pip install playwright
python -m playwright install chromium
python qa/verify.py --browser
```

GitHub also builds the Docker stack and checks that an order for two bags gets a packing slip. [Docker test](.github/workflows/compose.yml)
