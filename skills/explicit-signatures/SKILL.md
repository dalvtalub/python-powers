---
name: explicit-signatures
description: Use when writing or changing a Python function or method signature. Name the parameters a function actually uses; no bare `*` for style, no `*args` / `**kwargs` for a known call shape.
---

# Explicit Signatures: No Bare `*`, No Unnecessary `*args` / `**kwargs`

Name the parameters a function actually uses, as normal positional or defaulted parameters, so call sites, types, and
behavior stay clear. Do not force keyword-only arguments with a bare `*`, and do not hide a fixed, known parameter list
behind `*args` / `**kwargs`.

## Rule

- Prefer normal positional or defaulted parameters: `def foo(a: int, b: bool = False)`.
- Do not introduce `def foo(a: int, *, b: bool = False)` just for style, readability, or "best practice".
- Do not add `*args` or `**kwargs` "for flexibility" when the caller already knows the shape.
- Do not pass through `**kwargs` just to avoid listing a few optional fields.
- When editing existing code, keep existing `*`, `*args`, and `**kwargs` unless the task requires changing that
  signature. Do not refactor existing signatures to add `*`.

## When They Are Acceptable

Only when genuinely required, for example:

- decorator factories that support both `@decorator` and `@decorator(...)` call styles
- generic wrappers that forward to another callable and must preserve its unknown signature
- forwarding to a third-party API whose options are open-ended and intentionally dynamic
- a framework boundary where the signature is defined externally and cannot be narrowed safely
- a public API where positional arguments would be unsafe or ambiguous, and that constraint is intentional

## Examples

```python
# ❌ BAD — known parameters hidden behind kwargs
def build_request(url: str, **kwargs) -> Request:
    return Request(url=url, headers=kwargs.get("headers"), timeout=kwargs.get("timeout"))


# ✅ GOOD — explicit parameters
def build_request(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: float | None = None,
) -> Request:
    return Request(url=url, headers=headers, timeout=timeout)


# ❌ BAD — fixed call shape, but args/kwargs anyway
def score(order: Order, *args, **kwargs) -> Score:
    return model.run(order, rules=kwargs["rules"])


# ✅ GOOD — call with explicit fields
def score(order: Order, rules: frozenset[Rule]) -> Score:
    return model.run(order, rules=rules)


# ✅ GOOD — explicit parameters, no bare *
def build_service(
    monkeypatch: pytest.MonkeyPatch,
    enabled_features: frozenset[Feature] | None = None,
) -> Service:
    ...


# ❌ BAD — bare * added without a real need
def build_service(
    monkeypatch: pytest.MonkeyPatch,
    *,
    enabled_features: frozenset[Feature] | None = None,
) -> Service:
    ...


# ✅ GOOD — decorator factory needs keyword-only config
def trace(_func: Callable[P, R] | None = None, *, span_name: str | None = None) -> ...:
    ...


# ✅ GOOD — true forwarding wrapper
async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
    return await func(*args, **kwargs)
```
