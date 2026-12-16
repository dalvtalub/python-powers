---
name: dependency-injection
description: Use when code needs a database session, HTTP client, SDK client, clock, settings, or another collaborator in Python, or when about to create a module-level client, singleton, or global. Pass dependencies in through the constructor or arguments and build them once at the composition root.
---

# Dependency Injection

A function or class receives the collaborators it uses; it does not create them, import a global instance, or reach
into the environment for them. Objects are built once at the composition root (the app factory, `main()`, the
worker entry point) and passed down. No container framework is needed: constructors and arguments are enough.

## No module-level clients or singletons

```python
# ❌ BAD — created at import time, impossible to configure or replace in a test
import boto3
import httpx

s3 = boto3.client("s3")
http = httpx.Client(base_url="https://users.example.com")


def store_avatar(user_id: int, data: bytes) -> None:
    s3.put_object(Bucket="avatars", Key=str(user_id), Body=data)


# ✅ GOOD — the collaborator is a parameter; the entry point builds it
class AvatarStore:
    def __init__(self, s3: S3Client, bucket: str) -> None:
        self._s3 = s3
        self._bucket = bucket

    def save(self, user_id: int, data: bytes) -> None:
        self._s3.put_object(Bucket=self._bucket, Key=str(user_id), Body=data)


def main() -> None:
    settings = Settings()
    avatars = AvatarStore(s3=boto3.client("s3"), bucket=settings.avatar_bucket)
    serve(avatars=avatars)
```

Also avoid the hidden versions of the same thing: `@lru_cache` on a `get_client()` called from deep inside the
code, a class attribute holding a shared instance, a `_instance` / `get_instance()` singleton, or `settings = Settings()`
imported from a module and read everywhere.

## Time, randomness, and ids are dependencies too

```python
# ❌ BAD — the result depends on the day the code runs
def is_expired(token: Token) -> bool:
    return token.expires_at < datetime.now(UTC)


# ✅ GOOD — the caller supplies the moment
def is_expired(token: Token, now: datetime) -> bool:
    return token.expires_at < now
```

For a class that needs the current time repeatedly, inject a `Callable[[], datetime]` and pass
`lambda: datetime.now(UTC)` at the root.

## Depend on what you use

- Type the dependency with the narrowest interface the code needs: a `Protocol` of two methods, a callable, or a
  plain value. Pass `bucket: str`, not the whole `Settings` object, when the class reads one field.
- Do not inject what never varies and has no I/O: a pure function, a constant, a dataclass.
- Keep constructors free of I/O. `__init__` stores collaborators; connecting, reading files, and network calls happen
  in a method or at the root.

## Framework injection

Use the framework's mechanism at the edge only: FastAPI `Depends`, Django settings in views, Celery task arguments.
The provider function builds or fetches the object and passes it to the use case as a normal argument. Business code
never calls `Depends`, never imports `request`, and never reads the framework's global app object.

```python
# ✅ GOOD — FastAPI wires; the use case stays framework-free
def refund_order(
    session: Session = Depends(get_session), payments: Payments = Depends(get_payments)
) -> RefundOrder:
    return RefundOrder(orders=SqlOrders(session), payments=payments)
```

## Tests

Injection is what makes tests simple: pass an in-memory fake, a fixed clock, or a stub client into the constructor.
If a test needs `patch("module.client")` to replace a global, the code under test should take that client as a
parameter instead.
