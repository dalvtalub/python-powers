---
name: no-circular-imports
description: Use when adding an import between Python modules, when an ImportError or partially initialized module error appears, or when tempted to use a function-level import or `TYPE_CHECKING` to break a cycle. A cycle means the code is in the wrong place.
---

# No Circular Imports

A circular import is a signal that the code is in the wrong place, not a problem to work around.

If module A needs B and B needs A, the shared concept belongs somewhere else.

## Rule

- Never introduce a circular import between modules.
- Do not hide a cycle with a function-level (deferred) import, an `import module` alias, or `TYPE_CHECKING`-only
  tricks that keep the wrong dependency direction.
- Fix the cause instead: move the shared type, enum, constant, or protocol to the layer both sides already depend on,
  or move the logic to the module that owns it.
- Keep dependency direction one-way between layers, for example
  `api, workers → services → infrastructure → core`, where `core` depends on nothing above it. Use the project's own
  layer order when it documents one.
- Never import from a higher layer downward (no `core` importing `services`, no `infrastructure` importing
  `services`, no `services` importing `api`).
- If a cycle appears while editing, stop and re-place the code before continuing.

## When a Deferred Import Is Acceptable

Only for a real external constraint, not to break a cycle you created, for example:

- an optional or heavy third-party dependency that must be imported lazily
- a plugin or entry-point registry loaded at runtime by design

## Examples

```python
# ❌ BAD — cycle between service and strategy
# app/services/billing/orchestrator.py
from app.services.billing.strategy.registry import build_strategy

# app/services/billing/strategy/registry.py
from app.services.billing.orchestrator import BillingContext


# ❌ BAD — cycle hidden behind a local import
def build_strategy(plan: Plan) -> Strategy:
    from app.services.billing.orchestrator import BillingContext

    ...


# ✅ GOOD — shared type moved down to a module both sides depend on
# app/services/billing/schemas/context.py
class BillingContext(BaseModel): ...


# app/services/billing/orchestrator.py
from app.services.billing.strategy.registry import build_strategy
from app.services.billing.schemas.context import BillingContext

# app/services/billing/strategy/registry.py
from app.services.billing.schemas.context import BillingContext
```
