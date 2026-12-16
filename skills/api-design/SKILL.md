---
name: api-design
description: Use when adding or changing an HTTP endpoint, request or response schema, or API contract in a Python web service (FastAPI, Django REST Framework, Flask, Litestar). Separate request/response schemas from domain and ORM models, keep handlers thin, paginate lists, and never break existing clients.
---

# API Design

An API is a contract with clients you do not control. Keep it explicit, stable, and separate from how the service
stores data.

## Schemas are not models

```python
# ❌ BAD — the ORM row is the response; adding a column leaks it, renaming one breaks clients
@router.get("/orders/{order_id}")
def get_order(order_id: int, session: Session = Depends(get_session)) -> OrderRow:
    return session.get(OrderRow, order_id)


# ✅ GOOD — explicit request and response schemas, mapped from the domain
class OrderResponse(BaseModel):
    id: int
    status: OrderStatus
    total: Decimal
    created_at: datetime

    @classmethod
    def from_domain(cls, order: Order) -> "OrderResponse":
        return cls(id=order.order_id, status=order.status, total=order.total(), created_at=order.created_at)


@router.get("/orders/{order_id}")
def get_order(order_id: int, orders: Orders = Depends(get_orders)) -> OrderResponse:
    return OrderResponse.from_domain(orders.get(order_id))
```

- Separate schemas for create, update, and read (`OrderCreate`, `OrderUpdate`, `OrderResponse`). Clients never send
  `id`, `created_at`, or `status` they are not allowed to set.
- Validate at the edge with the schema: types, ranges, lengths, enums. The domain still enforces its own rules.
- Money is a `Decimal` (or integer minor units), times are timezone-aware ISO 8601, ids are stable.

## Thin handlers

A handler parses input, calls one use case, and maps the result or domain error to a response (see
`layered-boundaries` and `domain-errors`). No queries, no business rules, no calls to three services in a row.

## Resources and status codes

| Action | Method and path | Success |
| --- | --- | --- |
| list | `GET /orders` | 200 with a page |
| read | `GET /orders/{id}` | 200, or 404 |
| create | `POST /orders` | 201 with the created resource |
| full or partial update | `PUT` / `PATCH /orders/{id}` | 200 with the resource |
| delete | `DELETE /orders/{id}` | 204 |
| action that is not CRUD | `POST /orders/{id}/refund` | 200 or 202 |

- Use 400/422 for invalid input, 401 unauthenticated, 403 forbidden, 404 missing, 409 conflict with current state.
  Never 200 with `{"success": false}`.
- One error body shape across the API, for example `{"error": "RefundTooLarge", "detail": "..."}`.
- Plural nouns, lowercase, kebab-case or snake_case consistent with the existing API.

## Lists are paginated from day one

```python
class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None


@router.get("/orders")
def list_orders(cursor: str | None = None, limit: int = Query(50, ge=1, le=200)) -> Page[OrderResponse]: ...
```

Prefer cursor pagination for large or changing tables. Always cap `limit`. Never return an unbounded list.

## Do not break clients

- Adding an optional field or a new endpoint is safe. Removing or renaming a field, changing its type, making an
  optional input required, or changing a status code is breaking.
- For a breaking change, add a new version (`/v2/...` or a new field) and keep the old one working until clients
  move. Mark the old one `deprecated=True` in the route.
- Non-idempotent creates that clients may retry (payments, orders) accept an `Idempotency-Key` header.

## Documentation and tests

- Give routes a `response_model` or return annotation, a summary, and documented error responses so the OpenAPI
  schema is accurate.
- Test endpoints through the HTTP client (`TestClient`, `httpx.AsyncClient`) for status codes and response shape;
  test business rules at the use-case level.
