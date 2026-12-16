---
name: database-migrations
description: Use when changing a database schema, ORM model columns or tables, or writing an Alembic or Django migration in Python. Generate migrations with the tool, review them, keep them small and reversible, and make every step safe to deploy while the old code is still running.
---

# Database Migrations

A migration runs against production data while the previous version of the code is still serving traffic. Write
each one so that both the old and the new code work after it runs.

## Use the tool, then read the result

- Change the model, then generate: `uv run alembic revision --autogenerate -m "add orders.refunded_at"` or
  `uv run python manage.py makemigrations`. Do not hand-write a migration the tool can generate, and never edit the
  schema directly in the database.
- Read the generated file. Autogenerate misses or misreads renames (drop + add), server defaults, enum changes,
  constraints with names, and type changes. Fix it before committing.
- Never edit a migration that has been merged or deployed. Write a new one.
- One migration per logical change, with a descriptive message. Keep schema and data changes in separate migrations.

## Expand, migrate, contract

Breaking changes are split across deployments:

| Change | Safe sequence |
| --- | --- |
| add a required column | add it nullable (or with a server default) → backfill → make it `NOT NULL` in a later migration |
| rename a column | add the new column → write to both, backfill → read the new one → drop the old one later |
| drop a column | stop reading and writing it in code and deploy → drop it in a later migration |
| change a type | new column with the new type, as for a rename |

```python
# ❌ BAD — fails on a table with rows, and the old code inserting without the column breaks
op.add_column("orders", sa.Column("currency", sa.String(3), nullable=False))


# ✅ GOOD — step one: safe for old code and existing rows
op.add_column("orders", sa.Column("currency", sa.String(3), nullable=True, server_default="EUR"))
```

## Keep locks short

- On Postgres, create indexes on existing large tables concurrently:
  `op.create_index("ix_orders_user_id", "orders", ["user_id"], postgresql_concurrently=True)` inside
  `with op.get_context().autocommit_block():`. In Django, use `AddIndexConcurrently` with `atomic = False`.
- Add foreign keys and check constraints as `NOT VALID`, then `VALIDATE CONSTRAINT` in a separate step.
- Set a `lock_timeout` for migrations so a blocked `ALTER TABLE` fails fast instead of queueing all traffic behind
  it.
- Backfill large tables in batches from a script or a job, not in one `UPDATE` inside the migration.

## Reversible

- Write a real `downgrade()` (or let Django derive the reverse). If a step cannot be reversed without losing data,
  say so in the downgrade by raising, not by silently passing.
- Data migrations do not import application models, which change over time. Use `op.execute` with SQL or
  `sa.table()` definitions in Alembic, and `apps.get_model()` in Django.

## Check before you finish

- Run the migration up, down, and up again against a local database with data.
- Check that the models and the migrations agree: `uv run alembic check` or
  `uv run python manage.py makemigrations --check --dry-run`.
- Indexes for every new foreign key and for new columns that queries filter or join on (see `data-access`).
- Mention in the PR description which migrations lock tables or need a separate deploy step.
