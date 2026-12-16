---
name: service-runtime
description: Use when writing the entry point, startup, shutdown, health checks, background workers, or outbound-call retries of a Python service. Stateless processes, graceful shutdown on SIGTERM, liveness and readiness checks, and bounded retries with backoff on idempotent calls only.
---

# Service Runtime

A service runs as several replaceable processes behind a load balancer or a queue. Any instance may be started,
stopped, or killed at any time. Write the runtime code for that.

## Stateless processes

- Keep no state that must survive a restart in memory or on the local disk: sessions, uploads, job progress,
  rate-limit counters. Put it in the database, cache, object storage, or queue.
- An in-process cache is fine for data that can be rebuilt; give it a size limit and a TTL.
- Do not rely on two requests from one user reaching the same instance.

## Startup and shutdown

```python
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    engine = create_async_engine(str(settings.database_url), pool_pre_ping=True)
    http = httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    app.state.container = Container(engine=engine, http=http)
    yield
    await http.aclose()
    await engine.dispose()


app = FastAPI(lifespan=lifespan)
```

- Open pools and clients once at startup; close them at shutdown. Nothing connects at import time.
- Fail fast at startup when configuration is invalid (see `config-at-the-edge`), not on the first request.
- On SIGTERM, stop accepting new work, finish in-flight requests or jobs within the grace period, then exit.
  Uvicorn, Gunicorn, Celery, and most frameworks do this when the process receives the signal directly. In a
  container that means the app is PID 1 or runs under an init that forwards signals (see `dockerfile`).
- A hand-written worker loop checks a stop flag set by a signal handler, and does not start a new job after it.

```python
stop = asyncio.Event()
loop.add_signal_handler(signal.SIGTERM, stop.set)

while not stop.is_set():
    job = await queue.get_next(timeout=1)
    if job is not None:
        await handle(job)
```

## Health checks

| Check | Answers | Checks |
| --- | --- | --- |
| liveness `/health/live` | is the process stuck? | only that the event loop or worker responds; no dependencies |
| readiness `/health/ready` | should it receive traffic? | the dependencies it cannot work without (database ping), with a short timeout |

A liveness check that pings the database restarts every instance when the database blips. Keep it dependency-free.

## Calls to other services

- Every outbound call has a timeout (see `async-discipline`).
- Retry only transient failures (connection errors, timeouts, 502/503/504, 429) and only idempotent operations, or
  ones made idempotent with an idempotency key. Never blindly retry a `POST` that charges money.
- Retry a few times with exponential backoff and jitter, and respect `Retry-After`. Use the project's retry library
  (`tenacity`, `stamina`, the client's own transport retries) instead of a hand-written loop.

```python
@stamina.retry(on=httpx.TransportError, attempts=3, timeout=10)
async def fetch_rates(client: httpx.AsyncClient) -> Rates:
    response = await client.get("/rates")
    response.raise_for_status()
    return Rates.model_validate(response.json())
```

- Do not stack retries at several layers (client, adapter, use case, job queue): the attempts multiply.

## Background work

- Work that may take longer than a request, or must survive a restart, goes to a queue (Celery, arq, RQ, a cloud
  queue) with explicit retry and dead-letter settings, not to a thread or `create_task` in the web process.
- Jobs are idempotent: running one twice gives the same result as running it once, because queues deliver at least
  once.
- Scheduled jobs run in one place (a scheduler or the queue's beat), not on every web replica.
