---
name: avoid-unnecessary-try-except
description: Use when about to write `try/except` in Python. Prefer guards, membership checks, `.get()`, and early returns for expected misses; keep `try/except` for real I/O boundaries, cleanup, and recovery that adds context.
---

# Avoid Unnecessary try/except

Do not use `try/except` for control flow when the same outcome is clearer without it.

Before adding `try/except`, prefer:

- membership checks: `if key in mapping`
- guards and early returns
- iteration over known options
- `dict.get(...)` / `.get(..., default)` when a missing key is expected
- parsing helpers that return `None` or a result type instead of raising for normal misses

## Avoid

```python
# ❌ BAD — try/except for an expected lookup miss
try:
    return Status[value]
except KeyError:
    pass
```

```python
# ❌ BAD — broad except hides every failure, including bugs
try:
    process(order)
except Exception:
    pass
```

## Prefer

```python
# ✅ GOOD — explicit lookup over known values
for status in Status:
    if value in (status.value, status.name):
        return status
```

```python
# ✅ GOOD — membership before access
if key in settings_by_name:
    return settings_by_name[key]
```

## When try/except is fine

Use `try/except` when it is the right tool, not a shortcut:

- a real integration or I/O boundary may fail operationally
- cleanup in `finally` is required
- catching a specific exception adds useful recovery or context at that layer
- EAFP is genuinely simpler than multiple pre-checks for the same edge case

Do not replace useful error handling with broad `try/except` just to avoid writing an explicit check.
