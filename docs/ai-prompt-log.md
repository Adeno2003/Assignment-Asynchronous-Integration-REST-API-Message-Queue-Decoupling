# AI prompt log

Tool used: ChatGPT (Codex). The student supplied the repository link and the full assignment brief, then asked the assistant to complete it. The assistant selected coffee packing, FastAPI and Redis Streams, wrote the initial draft, tested its crash behavior and revised the implementation.

## Student messages

1. The GitHub connector was tagged, the assignment was attached, and this repository URL was supplied: https://github.com/Adeno2003/Assignment-Asynchronous-Integration-REST-API-Message-Queue-Decoupling
2. Exact follow-up: “do this assignment for me”

## Prompt in the supplied assignment

The following is the exact sample prompt embedded in the uploaded brief. The bracketed choices are part of that text. The implementation choices above were made during this session.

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

## Audit trail

The initial worker used Redis Streams, read new records and acknowledged them after the simulated work. Killing that worker during packing left one pending entry. Five seconds after starting a replacement, the draft still showed processing. The final worker reclaims idle messages and commits each packing slip and its acknowledgment together. The README links to the preserved draft, the final implementation and the test procedure.
