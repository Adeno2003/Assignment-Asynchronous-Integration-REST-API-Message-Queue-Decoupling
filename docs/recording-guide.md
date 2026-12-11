# Six-minute recording guide

Set your webcam in a corner where it leaves the order status, terminal output and Network panel visible. Record your face and screen together. Use the cues below in your own words. The pauses give you time to point out the evidence on screen.

## Before pressing Record

1. Start Docker Desktop. In the repository folder run `docker compose up --build -d`. Wait for `docker compose ps` to show Redis, the API and the worker running.
2. Open the dashboard at http://localhost:8000. Open DevTools with **F12**, select **Network**, turn on **Preserve log** and filter by **Fetch/XHR**. Put the dashboard and your terminal side by side.
3. Open the README diagram and the two worker versions linked in the audit table in separate tabs. Try one order, let it finish, and check your microphone. For a fresh order list, use a new private browser window.
4. Keep the crash commands below ready to paste. Wait for the previous orders to finish before starting the crash test.

| Time | Show on screen | Talking points |
| --- | --- | --- |
| 0:00–0:45 | README diagram. Follow an order with the pointer. | “My project is a coffee packing desk. The customer chooses a roast and a bag count. The API saves the job and puts its ID in Redis. A separate worker takes one order at a time. The browser asks the API for updates.” |
| 0:45–1:30 | Draft worker's `xreadgroup` call and final worker's `xautoclaim` call. | “The first draft read only new messages. I can show what goes wrong if the worker dies halfway through an order. Redis still has the order, but the new worker used to skip it. The final worker also checks for deliveries left pending and claims them after a short wait.” |
| 1:30–2:15 | Submit one order. Click the POST in Network, show **202**, **Location** and the ID. | “I ordered two bags. The API accepted my order in the time shown here. This ID lets me check the same order later. I can already use the form again while packing continues.” |
| 2:15–3:15 | Select a polling GET, open **Response**, and show the job ID. Point to the completed slip and the worker logs. | “The GET returns 200 because the lookup worked. Its response tells me whether packing is still going. After about four seconds the worker saves one slip and acknowledges the delivery. Here is the same ID in the logs.” |
| 3:15–3:55 | Click **Submit 5 orders**, then run the group command. Point to `lag`, then refresh the command after a few seconds. | “Five orders arrived together. This worker handles one at a time. Lag counts messages the group has not picked up yet. Watch that number go down as each order moves through the desk.” |
| 3:55–4:25 | After all five complete, kill the idle worker. Submit one order, show **queued**, then start the worker using the timed command pair below. | “I’m setting up a repeatable crash. This order is already saved. I’ll start the worker, let it pick up the order, and interrupt it before the four-second packing step finishes.” |
| 4:25–5:15 | Show one pending entry. Submit two more orders while the worker is down. Restart. Show all three complete, `pending=0` and the **RECLAIM** and **ACK** log entries. | “Pending means Redis delivered the order and is still waiting for acknowledgment. The API accepted two more while the packer was down. After the restart, all three IDs have packing slips. Here is the original message being reclaimed.” |
| 5:15–6:20 | Return to diagram and finished orders. Briefly show audit and QA tables. | “The queue helps when many customers arrive together. It also lets the API keep taking orders while the worker restarts. The trade-off is that customers need an order ID and status updates. Running a broker means I also have to watch backlog and failed messages. An order can arrive twice, so the worker saves only one slip per ID. Messages it can’t process go into a separate queue for review.” |

### Commands to keep beside the recording

For the first single order and the burst, use the dashboard buttons. Show logs and backlog with these commands.

```sh
docker compose logs --tail=12 api worker
docker compose exec -T redis redis-cli XINFO GROUPS orders
```

After the burst finishes, stop the idle worker.

```sh
docker compose kill -s SIGKILL worker
```

Click **Submit order** once. The job stays queued. In **PowerShell**, paste the next three lines together. In **Bash**, replace `Start-Sleep -Seconds 2` with `sleep 2`.

```powershell
docker compose up -d worker
Start-Sleep -Seconds 2
docker compose kill -s SIGKILL worker
```

Confirm one pending delivery with the first command below. If pending is zero, restart the worker, submit one new job and kill the worker as soon as the browser shows **processing**. Submit two more orders with the worker stopped. Show their IDs, then restart.

```sh
docker compose exec -T redis redis-cli XPENDING orders packers
docker compose up -d worker
docker compose logs --tail=30 worker
```

After the three jobs complete, repeat the last log command and the pending check. Point to `RECLAIM` and `ACK completed`. Leave a few seconds at the end so the viewer can read the results.

## Canvas submission

Upload your recording as **Unlisted** or **Public**. Test the video link in a private window. Use these timestamps if they match your finished video, or adjust them.

```text
Week 06 Hands-On Assignment Submission

Live Demo URL: N/A - Local Docker Architecture
GitHub Repository: https://github.com/Adeno2003/Assignment-Asynchronous-Integration-REST-API-Message-Queue-Decoupling
Video Demonstration: [paste your actual recording URL here]

Video timestamps
0:00 - Architecture diagram and AI messaging audit
1:30 - Live order submission and HTTP 202
3:15 - Queue buffering and worker crash recovery
5:15 - Conclusion and trade-offs
```
