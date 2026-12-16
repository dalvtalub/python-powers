---
name: module-structure
description: Use when creating a new Python package, module, or folder, splitting a large file, or deciding where a new class or function goes. Group code by feature rather than by technical kind, keep a small public API per package, and keep files cohesive.
---

# Module Structure

Put code next to the code it changes with. A reader looking for "how refunds work" should open one folder, not five.

## Group by feature, not by kind

```text
# ❌ BAD — one folder per technical kind; every feature is scattered across all of them
shop/
  models/      order.py  user.py  refund.py
  services/    order_service.py  user_service.py  refund_service.py
  schemas/     order.py  user.py  refund.py
  utils/       helpers.py  validators.py

# ✅ GOOD — one package per feature; shared kernel only for what is truly shared
shop/
  orders/      __init__.py  domain.py  service.py  repository.py  api.py
  refunds/     __init__.py  domain.py  service.py  api.py
  users/       __init__.py  domain.py  client.py
  shared/      money.py  ids.py
  main.py
```

Inside a feature, split by layer only when the feature is big enough (see `layered-boundaries`). A small feature can
be one module.

Follow the structure the project already uses. Do not reorganize an existing codebase as a side effect of another
change; propose it to the user instead.

## Small public API per package

- A feature package exposes what other features may use in its `__init__.py` (or in one clearly public module).
  Other packages import from there, not from its internals.
- Names that are only used inside a module start with `_`. Modules only used inside a package can start with `_` too.
- Do not re-export everything with `from .x import *`. List the public names explicitly, so the API is visible and
  unused re-exports are noticed.

```python
# shop/refunds/__init__.py
from shop.refunds.domain import Refund, RefundTooLarge
from shop.refunds.service import RefundOrder

__all__ = ["Refund", "RefundOrder", "RefundTooLarge"]
```

```python
# ❌ BAD — reaching into another feature's internals
from shop.refunds._limits import _eur_limit

# ✅ GOOD
from shop.refunds import RefundOrder
```

## Cohesive files

- A module holds one concept and the things that change with it. Split when a file mixes unrelated concerns, not
  when it passes an arbitrary line count.
- Do not create a file per class by habit. A dataclass, its enum, and its error belong together.
- Avoid catch-all names: `common.py`, `helpers.py`, `misc.py`, `utils/`, `core.py` without a clear meaning. Name the
  module after what it holds (`money.py`, `retry.py`). See `no-needless-abstractions`.
- Shared code moves down to `shared/` only when a second feature needs it, and only the shared part moves.

## Dependencies between features

- Features depend on each other through their public API, and the graph stays acyclic (see `no-circular-imports`).
- When two features need each other, the shared concept is missing: extract it, or let one feature publish an event
  or call a port the other implements.

## Entry points

Keep `main.py`, `app.py` (the app factory), CLI commands, and worker definitions at the top of the package. They
wire features together and contain no business logic. Tests mirror the package layout: `tests/orders/`,
`tests/refunds/`.
