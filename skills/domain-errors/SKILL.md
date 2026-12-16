---
name: domain-errors
description: Use when defining exceptions, raising errors from business logic, or mapping errors to HTTP status codes, CLI exit codes, or task retries in Python. Raise specific domain exceptions in the core and translate them once at the edge; never leak library exceptions or return error codes.
---

# Domain Errors

Business code raises exceptions that name what went wrong in business terms. The edge (HTTP handler, CLI command,
worker) translates them into a status code, exit code, or retry decision in one place.

## Define specific domain exceptions

```python
class ShopError(Exception):
    pass


class OrderNotFound(ShopError):
    def __init__(self, order_id: int) -> None:
        super().__init__(f"Order {order_id} does not exist")
        self.order_id = order_id


class RefundTooLarge(ShopError):
    def __init__(self, order_id: int, amount: Decimal, limit: Decimal) -> None:
        super().__init__(f"Refund of {amount} for order {order_id} exceeds the limit {limit}")
        self.order_id = order_id
        self.amount = amount
        self.limit = limit
```

- One base class per service or package, so the edge can tell expected errors from bugs.
- One exception per distinct situation the caller may handle differently. Carry the data as attributes and write a
  message a human can act on.
- Do not create an exception class per function, and do not raise bare `Exception` or `ValueError("refund too
  large")` for a business rule: the caller cannot handle it without matching strings.

## Translate infrastructure errors at the adapter

```python
# ❌ BAD — the core sees SQLAlchemy and httpx exceptions
def get(self, order_id: int) -> Order:
    return self._session.execute(select(OrderRow).where(OrderRow.id == order_id)).scalar_one().to_domain()


# ✅ GOOD — the repository speaks the domain's language
def get(self, order_id: int) -> Order:
    row = self._session.get(OrderRow, order_id)
    if row is None:
        raise OrderNotFound(order_id)
    return row.to_domain()
```

When you do catch a library exception to translate it, chain it: `raise PaymentDeclined(order_id) from error`.

## Map once at the edge

```python
# ✅ GOOD — one mapping for the whole API
STATUS_BY_ERROR: dict[type[ShopError], int] = {
    OrderNotFound: status.HTTP_404_NOT_FOUND,
    RefundTooLarge: status.HTTP_422_UNPROCESSABLE_ENTITY,
    OrderNotPaid: status.HTTP_409_CONFLICT,
}


@app.exception_handler(ShopError)
async def shop_error_handler(request: Request, error: ShopError) -> JSONResponse:
    status_code = STATUS_BY_ERROR.get(type(error), status.HTTP_400_BAD_REQUEST)
    return JSONResponse(status_code=status_code, content={"error": type(error).__name__, "detail": str(error)})
```

- Unexpected exceptions are not mapped: they reach the framework's 500 handler and the error tracker with the full
  traceback.
- Never return internal details (SQL, stack traces, hostnames) in the response body.
- CLI: map `ShopError` to a message on stderr and a non-zero exit code; let bugs crash with a traceback.
- Workers: decide per exception type whether to retry (timeouts, `ServiceUnavailable`) or fail permanently
  (validation, `OrderNotFound`).

## Do not

- Return `None`, `False`, or `(ok, error)` tuples to signal a failure the caller must notice. Raise instead, or
  return a typed result only where a miss is a normal outcome (`find_order() -> Order | None`).
- Catch an exception just to log it and re-raise; log once, where it is handled.
- Use exceptions for ordinary control flow (see `avoid-unnecessary-try-except`).
