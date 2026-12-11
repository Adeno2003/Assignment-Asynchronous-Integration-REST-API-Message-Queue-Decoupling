# My Coffee Packing Desk demo

This script runs about five minutes with the clicks and the packing time. The italic lines are things to show. The regular lines are what I can say.

**Before recording.** Start Docker Desktop. In the project folder, run `docker compose up --build -d`, then `docker compose ps`. Open the [coffee desk](http://localhost:8000), the [diagram](../README.md#architecture-and-data-flow), and the two worker versions linked in the [audit](../README.md#ai-disclosure-and-audit). Put the terminal beside the dashboard. Open **F12 → Network → Fetch/XHR** and turn on **Preserve log**. Turn on the webcam and keep the order list visible.

## 0:00–0:45 | How my coffee desk works

*Show the roast and bag count on the dashboard. Switch to the diagram and follow one order.*

Hi, my name is Aden. My project is a coffee packing desk. Say I want two bags of medium roast. I’d like an order number right away, even if there are five people ahead of me. This app lets me place that order and see when it’s ready.

Here’s where my order goes. The API takes it. Redis saves it and holds its place in line. That line is called a queue. A separate program, the worker, takes one order at a time and packs it. The desk can take my next order while the worker is busy.

## 0:45–1:25 | What happened in the first version

*Show the new-message read in the first worker and the line with `xautoclaim` in the current worker.*

I used ChatGPT to build and review the first version. The crash test caught something I can show on screen. When the worker stopped halfway through packing, Redis still had the order. But when the next worker started, it only asked for new orders. The first customer could keep seeing “processing.”

This line in the current worker asks Redis if there’s an unfinished order it can pick up. I’ll stop the worker during the demo and follow that same order after the restart.

## 1:25–2:25 | Place one order

*Pick Medium roast and two bags. Click **Submit order**. Point to the ID. In Network, open the POST and show its status and Location header. Then open a polling GET.*

I just ordered two bags. See the **202** next to the form? That means the desk accepted my order. Here’s my tracking number. The link in the response lets the browser check that same order.

There are three words to watch. **Queued** means waiting in line. **Processing** means the worker picked it up. **Completed** means packing is done. Now I can see my two bags and the roast on the packing slip.

Those GET requests are my browser asking, “Is it ready yet?” A **200** means the browser got an answer. The status inside that answer tells me how far my order got. In the recorded test, the desk answered in 1.8 milliseconds. The slip was ready after about four seconds.

## 2:25–3:10 | Watch five orders go through

*Click **Submit 5 orders**. Run the first command while the orders are packing. Run it again a few seconds later. Use the second command to show the service logs.*

```sh
docker compose exec -T redis redis-cli XINFO GROUPS orders
docker compose logs --tail=12 api worker
```

All five orders have their own numbers. In the terminal, **lag** means how many the worker still needs to pick up. On the dashboard I can watch the slips appear one at a time. Even though there’s only one packer, all five customers can get in line right away.

## 3:10–4:35 | Stop the worker mid-order

*Let the burst finish. Have the first command ready. Submit one fresh order. As soon as it shows **processing**, stop the worker. Check that Redis shows one pending delivery.*

```sh
docker compose kill -s SIGKILL worker
docker compose exec -T redis redis-cli XPENDING orders packers
```

I stopped the worker while it was packing. **Pending** means Redis handed out that order and is waiting for the worker to say, “I finished.” I’m keeping this ID on screen so I can find it again.

*Click **Submit order** twice while the worker is down. Show the two new IDs, then restart the worker.*

```sh
docker compose up -d worker
```

Both new customers got an order number while the packing worker was down. Now I’ve brought it back. I’m looking for three slips, including the one for the order I interrupted.

*Once all three show **completed**, check the logs and the pending count.*

```sh
docker compose logs --tail=30 worker
docker compose exec -T redis redis-cli XPENDING orders packers
```

**RECLAIM** is where the worker picks the unfinished order back up. **ACK** means the worker told Redis it finished. Now all three orders have packing slips and the pending count is zero.

## 4:35–5:15 | What the tests showed

*Show the [test results](../README.md#qa-results). Finish on the three completed orders.*

The tests checked one order, five orders at once, and a worker stopping during packing. Another test sent the same order ID through twice. It still got just one packing slip.

The part that helped me understand this assignment was clicking Submit while the worker was stopped. The desk could give me a number, and I could come back to that number and see my slip. The trade-off is that the customer has to check the status to know when it’s ready, and the shop has to keep Redis running. Thanks for watching.

### If the worker finishes before I can stop it

Stop the idle worker, place a fresh order, then paste the next three commands together in PowerShell. In Bash, use `sleep 2` for the middle line. Check `XPENDING` before continuing the demo.

```powershell
docker compose up -d worker
Start-Sleep -Seconds 2
docker compose kill -s SIGKILL worker
```

### My Canvas submission

Upload the finished screen-and-webcam recording as **Unlisted** or **Public**. Open the video in a private window to make sure the link works. Replace the placeholder and match the timestamps to the actual recording.

```text
Week 06 Hands-On Assignment Submission

Live Demo URL: N/A - Local Docker Architecture
GitHub Repository: https://github.com/Adeno2003/Assignment-Asynchronous-Integration-REST-API-Message-Queue-Decoupling
Video Demonstration: [my recording link]

Video timestamps
0:00 - How my coffee desk works
0:45 - The first draft and the worker fix
1:25 - One order and its tracking number
2:25 - Five orders in line
3:10 - Stop the worker and recover the order
4:35 - Tests and what I learned
```
