---
name: data-access
description: Use when writing database queries, repositories, ORM models, sessions, or transactions in Python (SQLAlchemy, Django ORM, SQLModel, asyncpg). Keep queries in repositories, one transaction per use case, no N+1 queries, no raw SQL built from strings.
---

# Data Access

The database is an edge of the system. Queries live behind a repository, the use case owns the transaction, and the
domain never sees a session.

## Queries live in repositories

```python
class SqlOrders:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, order_id: int) -> Order:
        row = self._session.get(OrderRow, order_id)
        if row is None:
            raise OrderNotFound(order_id)
        return row.to_domain()

    def unpaid_since(self, moment: datetime) -> list[Order]:
        statement = select(OrderRow).where(OrderRow.status == "new", OrderRow.created_at < moment)
        return [row.to_domain() for row in self._session.scalars(statement)]

    def add(self, order: Order) -> None:
        self._session.add(OrderRow.from_domain(order))
```

- A repository method has a name from the domain (`unpaid_since`), not a generic `filter(**kwargs)` that pushes query
  building into callers.
- It returns domain objects (or small read models), never ORM rows, `Query` objects, or lazy relationships.
- It does not commit. The use case decides when the unit of work ends.

In Django the model manager or a module of query functions plays this role; keep querysets out of views and
templates' business logic.

## One transaction per use case

```python
# ❌ BAD — each repository call commits; a failure halfway leaves half the change saved
def transfer_credit(source_id: int, target_id: int, amount: Decimal) -> None:
    accounts.withdraw(source_id, amount)
    session.commit()
    accounts.deposit(target_id, amount)
    session.commit()


# ✅ GOOD — one unit of work; all or nothing
def transfer_credit(session_factory: sessionmaker[Session], source_id: int, target_id: int, amount: Decimal) -> None:
    with session_factory.begin() as session:
        accounts = SqlAccounts(session)
        accounts.withdraw(source_id, amount)
        accounts.deposit(target_id, amount)
```

- Keep transactions short. No HTTP calls, sleeps, or user interaction inside one.
- One session per request or job, created at the edge and closed there. Never a module-level session.
- Side effects outside the database (emails, events) happen after the commit, or go through an outbox table written
  in the same transaction.

## No N+1 queries

```python
# ❌ BAD — one query for orders, then one per order for its items
orders = session.scalars(select(OrderRow)).all()
totals = [sum(item.price for item in order.items) for order in orders]


# ✅ GOOD — load the relationship up front, or aggregate in SQL
orders = session.scalars(select(OrderRow).options(selectinload(OrderRow.items))).all()

totals = session.execute(
    select(ItemRow.order_id, func.sum(ItemRow.price)).group_by(ItemRow.order_id)
).all()
```

Set relationships to `lazy="raise"` in new SQLAlchemy models so an accidental lazy load fails in tests instead of
running silently in production. In Django use `select_related` and `prefetch_related`.

## Safe queries

- Never build SQL with f-strings or `%` from values. Use the ORM, or `text()` with bound parameters:
  `text("select * from orders where id = :id").bindparams(id=order_id)`.
- Select the columns you need for large reads; paginate with keyset pagination (`where id > :last_id order by id
  limit :n`) rather than large `offset`s.
- Add an index in the migration that introduces a new filter or join column (see `database-migrations`).
- Bulk work uses bulk statements (`insert().values([...])`, `update().where(...)`), not a loop of single-row saves.

## Tests

Test repositories against a real database of the same engine (a container or a test database), not SQLite standing
in for Postgres and not mocked sessions. Test use cases with an in-memory fake repository.
