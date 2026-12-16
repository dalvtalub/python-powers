---
name: layered-boundaries
description: Use when adding a module, deciding where new code lives, or importing a framework, ORM, HTTP client, or SDK into business logic in a Python service. Keep domain logic free of I/O and frameworks; dependencies point inward, from the edges to the core.
---

# Layered Boundaries

A service has a core and edges. The core holds the business rules: entities, value objects, and the use cases that
combine them. The edges talk to the outside world: HTTP handlers, CLI commands, the database, queues, third-party
APIs. Dependencies point inward: the edges import the core, the core never imports the edges.

Follow the layout the project already has. When it has none and the service is more than a script, use this:

| Layer | Holds | May import |
| --- | --- | --- |
| `domain` | entities, value objects, domain errors, pure rules | the standard library, other domain modules |
| `application` (use cases) | one function or class per use case, ports (`Protocol`s) for what it needs | `domain` |
| `infrastructure` (adapters) | repositories, API clients, message publishers that implement the ports | `domain`, `application`, any library |
| `entrypoints` (api, cli, workers) | request parsing, auth, response mapping, wiring | everything |

## The core does no I/O

```python
# ❌ BAD — a business rule that needs a database session and an HTTP client to run
from sqlalchemy.orm import Session
import httpx

def approve_refund(session: Session, order_id: int) -> None:
    order = session.get(OrderRow, order_id)
    rate = httpx.get("https://fx.example.com/eur").json()["rate"]
    if order.total * rate > 500:
        raise RefundTooLarge(order_id)
    order.status = "refunded"
    session.commit()


# ✅ GOOD — the rule is pure; the use case asks ports for what it needs
def check_refund_limit(order: Order, rate: Decimal) -> None:
    if order.total * rate > REFUND_LIMIT:
        raise RefundTooLarge(order.order_id)


class Orders(Protocol):
    def get(self, order_id: int) -> Order: ...
    def save(self, order: Order) -> None: ...


def approve_refund(orders: Orders, rates: ExchangeRates, order_id: int) -> None:
    order = orders.get(order_id)
    check_refund_limit(order=order, rate=rates.to_eur(order.currency))
    orders.save(order.refunded())
```

`approve_refund` now runs in a test with an in-memory `Orders` and a fixed `ExchangeRates`, no mocks of library
internals.

## Framework types stay at the edge

- Route handlers parse the request into domain types, call one use case, and map the result or the domain error to
  a response. No business rules in handlers, no `Request`, `Response`, or `HTTPException` below them.
- ORM models (`Base` subclasses, SQLModel tables) are infrastructure. Map them to domain objects in the repository;
  do not pass them into the core and do not return them from the API.
- SDK response objects (`boto3` dicts, `stripe.Charge`) are converted to domain types in the adapter that calls the
  SDK.

```python
# ❌ BAD — the handler holds the rule and leaks the ORM row
@router.post("/orders/{order_id}/refund")
def refund(order_id: int, session: Session = Depends(get_session)) -> OrderRow:
    order = session.get(OrderRow, order_id)
    if order.status != "paid":
        raise HTTPException(409, "not paid")
    order.status = "refunded"
    session.commit()
    return order


# ✅ GOOD — the handler translates; the use case decides
@router.post("/orders/{order_id}/refund")
def refund(order_id: int, use_case: RefundOrder = Depends(refund_order)) -> OrderResponse:
    try:
        order = use_case(order_id)
    except OrderNotPaid as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return OrderResponse.from_domain(order)
```

## Enforce it with import-linter

When the project has layers, make the rule checkable instead of a convention. Add `import-linter` as a dev
dependency and a contract in `pyproject.toml`:

```toml
[tool.importlinter]
root_package = "shop"

[[tool.importlinter.contracts]]
name = "Layers point inward"
type = "layers"
layers = ["shop.entrypoints", "shop.infrastructure", "shop.application", "shop.domain"]
```

Run it with `uv run lint-imports`. The python-powers hook runs it after each edit when the project configures it.
A broken contract is fixed by moving code to the right layer or adding a port, never by adding an
`ignore_imports` entry.

## Do not over-layer

A small script, a one-endpoint service, or a CLI that wraps one library does not need four packages. Keep the core
pure even there (a function that computes, separate from the function that reads and writes), and add layers when
the code grows into them. Do not create empty layers or a port with a single trivial adapter "for later".
