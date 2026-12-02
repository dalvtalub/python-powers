---
name: no-needless-abstractions
description: Use when about to add a helper function, wrapper method, base class, or a `utils` / `helpers` module in Python. Keep logic where it belongs; no pass-through wrappers and no utils for one-off logic.
---

# No Needless Abstractions: Thin Wrappers and Utils

Keep logic where it belongs: inline in the caller, in the domain or service module, or in an existing helper that
already owns that concern. Do not add a function or method whose only job is to call another one, and do not add
`utils`, `*_utils.py`, or generic helper modules unless there is a clear need.

## Thin Wrapper Methods

If a wrapper adds no logic, call the underlying function or method directly instead.

```python
# ❌ BAD — one-line pass-through
def evaluate(self, order: Order) -> Result:
    return self._engine.evaluate(order)


class Service:
    def run(self, payload: Payload) -> Output:
        return self._pipeline.run(payload)


# ✅ GOOD — call the real implementation directly
result = self._engine.evaluate(order)
output = self._pipeline.run(payload)
```

Keep a wrapper only when it adds real behavior, for example:

- validation, normalization, or mapping of inputs/outputs
- error handling or context that the caller should not own
- logging, metrics, or tracing with stable call-site semantics
- a required framework boundary (`Protocol`, abstract base class, route handler contract)

Do not keep a wrapper "for future extension" or only to rename a call.

## Utils and Helper Modules

```python
# ❌ BAD — new utils file for one-off logic used in one place
# app/orders/string_utils.py
def normalize_label(value: str) -> str:
    return value.strip().lower()


# ❌ BAD — helper extracted only to shorten one function
def _build_context(order: Order) -> dict[str, str]:
    return {"id": order.id, "currency": order.currency}

def evaluate(order: Order) -> Result:
    return engine.run(_build_context(order))


# ✅ GOOD — keep one-use logic in the module that needs it
def evaluate(order: Order) -> Result:
    context = {"id": order.id, "currency": order.currency}
    return engine.run(context)


# ✅ GOOD — extend the existing domain module instead of a parallel utils path
# app/orders/currency.py (or an existing *_utils.py there)
```

Add or extend a util only when at least one of these is true:

- the same logic is reused in two or more call sites
- the helper is a stable integration boundary (parsing, encoding, provider SDK glue)
- extracting it materially simplifies a complex flow without hiding domain rules
- an existing `*_utils.py` or shared module already owns that category of behavior

Do not create utils "for later reuse", only to rename a call, or to avoid touching the module that actually owns the
behavior.
