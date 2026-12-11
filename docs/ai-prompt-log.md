# AI prompt log

I shared my repository and the assignment instructions with ChatGPT (Codex). ChatGPT chose the coffee order example, wrote the first API and worker, ran the crash test, and revised the code.

## My request

I attached the assignment and shared [my GitHub repository](https://github.com/Adeno2003/Assignment-Asynchronous-Integration-REST-API-Message-Queue-Decoupling). My follow-up message was:

> do this assignment for me

## Sample prompt from the assignment

The assignment included the following prompt. For this project, the choices were Python with FastAPI and Redis Streams.

Act as a senior distributed systems architect. Build a decoupled, event-driven service demonstrating synchronous REST ingestion and asynchronous message queue processing using [Language/Framework, e.g., Node.js/Express, Python/FastAPI, or Go] and [Broker, e.g., RabbitMQ, Redis/BullMQ, or AWS SQS].

The project must include:

1. Ingress REST API (Producer):

   - POST /api/jobs (or /orders): Validates input, generates a unique Job ID, pushes the payload onto a durable message queue, and IMMEDIATELY returns an HTTP 202 Accepted response with the Job ID.

   - GET /api/jobs/:id: Returns the current job status (e.g., 'queued', 'processing', 'completed', 'failed').

2. Message Broker:

   - A running broker instance (e.g., configured via Docker Compose for RabbitMQ or Redis).

3. Worker Service (Consumer):

   - Continuously listens on the queue.

   - Simulates work (e.g., a 3-5 second processing delay).

   - Updates the job status store upon completion.

   - Implements explicit message acknowledgments (ACK upon success, NACK/requeue on transient failure).

4. A lightweight frontend (or Postman collection / HTML dashboard) showing:

   - A button/form to submit jobs.

   - A live polling status indicator updating from 'queued' to 'processing' to 'completed'.



Provide the API code, worker consumer code, Docker Compose file for the broker, and step-by-step setup commands.

## What changed after the first draft

The first worker took new orders and marked them done after packing. The test stopped it in the middle of one order. Even with a replacement running, that order stayed on “processing.” The final worker checks Redis for unfinished orders, picks them up again, and saves one slip for each order ID. [Draft, fix and test results](../README.md#ai-disclosure-and-audit)
