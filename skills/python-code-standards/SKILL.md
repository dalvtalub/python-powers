---
name: python-code-standards
description: Use when writing, editing, or reviewing any Python code. General standards for design, readability, typing, and error handling that the other python-powers rules build on.
---

# Python Code Standards

## Design

- Prefer the simplest design that solves the task correctly; optimize for readability on the first read.
- Keep functions and files focused; split them when they start carrying multiple responsibilities.
- Prefer explicit control flow, straightforward data flow, and clear naming over compact but opaque abstractions or
  deep nesting.
- Avoid hidden behavior, side effects, and implicit coupling between layers.
- Avoid premature abstraction: no extra layers, base classes, or helpers until there is a real repeated need
  (`no-needless-abstractions`).
- Avoid boolean flags that turn a function into several modes when separate functions would be clearer.
- Avoid `isinstance` checks unless they are genuinely required at a boundary or for integration safety.
- Prefer direct domain concepts over generic utility code inside a business flow.
- If code is hard to explain, simplify it instead of documenting around it (`no-comments-unless-requested`).

## Placement

- When logic belongs to an existing module, extend that module before creating a parallel path.
- Keep integration-specific details (HTTP, SDKs, databases, queues) close to the integration boundary; keep business
  rules out of transport code (routes, request/response schemas, CLI entry points, one-off scripts).
- Keep the dependency direction one-way between layers (`no-circular-imports`).

## Types

- Type hints on every signature, explicit return types for non-trivial functions.
- Prefer typed domain objects and schemas (dataclasses, Pydantic models, `TypedDict`, `Protocol`) over loosely shaped
  dictionaries passed through several layers; improve vague types you touch (`precise-types`).

## Errors

- Catch exceptions at the layer that can add useful context or a meaningful fallback
  (`avoid-unnecessary-try-except`).
- Prefer failing clearly over silently swallowing invalid states.

## Examples

```python
# ❌ BAD — one function, two modes behind a flag
def export(report: Report, as_csv: bool = False) -> str:
    if as_csv:
        return ",".join(report.values)
    return json.dumps(report.values)


# ✅ GOOD — two functions, each does one thing
def export_csv(report: Report) -> str:
    return ",".join(report.values)


def export_json(report: Report) -> str:
    return json.dumps(report.values)
```

```python
# ❌ BAD — a loose dict travels through three layers
def load_user(user_id: int) -> dict:
    return {"id": user_id, "name": row["name"], "active": row["active"]}


# ✅ GOOD — a typed domain object
@dataclass(frozen=True)
class User:
    id: int
    name: str
    active: bool


def load_user(user_id: int) -> User:
    return User(id=user_id, name=row["name"], active=row["active"])
```

```python
# ❌ BAD — swallows an invalid state
def parse_amount(raw: str) -> Decimal:
    try:
        return Decimal(raw)
    except InvalidOperation:
        return Decimal(0)


# ✅ GOOD — fails clearly with context
def parse_amount(raw: str) -> Decimal:
    try:
        return Decimal(raw)
    except InvalidOperation as error:
        raise ValueError(f"Invalid amount: {raw!r}") from error
```
