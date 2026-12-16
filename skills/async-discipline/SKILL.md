---
name: async-discipline
description: Use when writing or changing async def code, asyncio tasks, or calls to network, database, or file I/O inside async code in Python. No blocking calls on the event loop, structured concurrency with TaskGroup, a timeout on every outside call, and bounded concurrency.
---

# Async Discipline

Async code is only fast when nothing blocks the event loop and every task has an owner. Follow these rules in
`async def` code.

## Never block the event loop

One blocking call stalls every request the process is serving.

```python
# ❌ BAD — sync I/O inside async def
async def fetch_user(user_id: int) -> User:
    response = requests.get(f"{USERS_API}/users/{user_id}")
    time.sleep(1)
    with open("audit.log", "a") as file:
        file.write(f"{user_id}\n")
    return User.model_validate(response.json())


# ✅ GOOD — async clients, asyncio.sleep, blocking work moved to a thread
async def fetch_user(client: httpx.AsyncClient, user_id: int) -> User:
    response = await client.get(f"/users/{user_id}")
    response.raise_for_status()
    await asyncio.sleep(1)
    await asyncio.to_thread(append_audit_line, user_id)
    return User.model_validate(response.json())
```

Blocking calls to watch for: `requests`, `urllib`, sync DB drivers (`psycopg2`, sync SQLAlchemy sessions), `boto3`,
`time.sleep`, `open()` on large files, `subprocess.run`, and CPU-heavy work (hashing, image processing, large JSON).
Use the async library (`httpx.AsyncClient`, `asyncpg`, `aiobotocore`, `asyncio.create_subprocess_exec`) or
`asyncio.to_thread`. CPU-bound work goes to a process pool.

Do not make a function `async` if it never awaits; keep pure logic sync and call it from async code.

## Structured concurrency

```python
# ❌ BAD — fire-and-forget tasks nobody awaits; errors vanish, cancellation leaks
for order in orders:
    asyncio.create_task(notify(order))


# ✅ GOOD — the TaskGroup owns the tasks; one failure cancels the rest and raises
async with asyncio.TaskGroup() as group:
    for order in orders:
        group.create_task(notify(order))
```

- Prefer `asyncio.TaskGroup` (3.11+) over `gather`. Use `gather(..., return_exceptions=True)` only when partial
  failure is expected and every result is inspected.
- A background task that must outlive a request belongs to the app's lifespan (started and cancelled there) or to a
  real queue, never to a bare `create_task`.
- Do not swallow `asyncio.CancelledError`. If you catch it to clean up, re-raise it.

## Timeouts on every outside call

```python
async with asyncio.timeout(5):
    payment = await payments.charge(order)
```

Or set the client's own timeout (`httpx.AsyncClient(timeout=5.0)`). No network, database, or queue call without a
bound; a hung dependency must not hang the service.

## Bound concurrency

```python
semaphore = asyncio.Semaphore(10)


async def fetch_limited(client: httpx.AsyncClient, user_id: int) -> User:
    async with semaphore:
        return await fetch_user(client, user_id)
```

Starting 10,000 requests at once exhausts connections and gets you rate-limited. Use a semaphore, the client's
connection limits, or a worker pool reading from an `asyncio.Queue`.

## Clients and resources

- Create one `AsyncClient`, connection pool, or session per process at startup and close it on shutdown (FastAPI
  `lifespan`, `async with` in `main`). Do not open a new client per call.
- Use `async with` for every resource that has `aclose()`.

## Tests

Test async code with `pytest-asyncio` or `anyio` (whichever the project uses). Use `asyncio.timeout` or the plugin's
timeout in tests that could hang.
