---
name: structured-logging
description: Use when adding logging, print statements for diagnostics, log levels, or log configuration in Python. Use the project's logger with structured fields, log at the boundary where something is handled, configure logging once at the entry point, and never log secrets.
---

# Structured Logging

Logs are data that a machine searches and a human reads during an incident. Make each line findable by its fields,
log each event once, and keep secrets out.

## Use the project's logger

Use what the project already configures (`structlog`, `loguru`, or the standard `logging`). Get a module logger at
the top of the module; never `print()` for diagnostics in application code.

```python
logger = logging.getLogger(__name__)
```

## Constant message, data in fields

```python
# ❌ BAD — data baked into the message; every line is unique and unsearchable
logger.info(f"Refund {refund.id} for order {order.order_id} approved, amount {refund.amount}")


# ✅ GOOD — standard logging
logger.info("refund approved", extra={"refund_id": refund.id, "order_id": order.order_id, "amount": str(refund.amount)})

# ✅ GOOD — structlog
logger.info("refund approved", refund_id=refund.id, order_id=order.order_id, amount=str(refund.amount))
```

With the standard library and no structured formatter, use lazy `%` arguments (`logger.info("refund %s approved",
refund.id)`), not f-strings, so formatting is skipped for disabled levels.

## Log where it is handled, once

- Log an error where it is handled, not at every layer it passes through. Catch-log-reraise at each level produces
  the same failure five times.
- Use `logger.exception("...")` inside `except` to keep the traceback; do not log `str(error)` alone.
- Business code raises domain errors (see `domain-errors`); the edge logs unexpected ones. Expected outcomes
  (`OrderNotFound` on a 404) are `info` or not logged at all.

```python
# ❌ BAD
try:
    charge(order)
except PaymentError as error:
    logger.error(f"payment failed: {error}")
    raise

# ✅ GOOD — let it propagate; the handler that decides what to do logs it
charge(order)
```

## Levels

| Level | For |
| --- | --- |
| `debug` | details only useful while developing; off in production |
| `info` | business events worth counting: order placed, refund approved, job finished |
| `warning` | something unexpected that was handled: a retry, a fallback, a deprecated input |
| `error` / `exception` | a request or job failed and someone may need to act |

Do not log inside tight loops at `info`. Summarize: one line with the count after the loop.

## Context, not repetition

Bind request-scoped context once (request id, user id, job id) with `structlog.contextvars.bind_contextvars` or a
`logging.Filter`/`LoggerAdapter` set up in middleware, instead of passing ids into every log call.

## Configuration once, at the entry point

- Configure handlers, formatters, and levels in `main()` or the app factory, never at import time in a library
  module, and never with `logging.basicConfig` in a module that others import.
- Write to stdout/stderr; the platform collects and ships logs. No log files or rotation inside a container.
- JSON output in production, readable console output in development, chosen by a setting.

## Never log

Passwords, tokens, API keys, session cookies, full card numbers, or whole request/response bodies that may contain
them. Log ids, not personal data: `user_id`, not email or address. Use `SecretStr` for secrets so an accidental log
shows `**********`.
