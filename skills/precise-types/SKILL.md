---
name: precise-types
description: "Use when a type checker (ty, mypy, pyright) or linter reports a diagnostic, when tempted to add `# type: ignore`, `# noqa`, a rule override, or `typing.Any`, or when a type is unclear. Fix the cause in the code instead of suppressing the diagnostic."
---

# Precise Types: Fix Type Errors, Do Not Suppress Them, No `Any` Placeholders

A type checker diagnostic is a finding about the code, not noise to silence. Fix the cause in the code instead of
hiding the diagnostic.

## Rule

- Never add project- or file-wide rule switches (`[tool.ty.overrides]`, `[tool.mypy.overrides]`,
  `reportXxx = false`, per-file `ruff` ignores) to make a checker pass.
- Do not add `# ty: ignore[...]`, `# type: ignore`, `# pyright: ignore`, or `# noqa` to a line you can change instead.
- When a diagnostic appears after upgrading a library or the checker, treat it as new information: the checker now
  sees a contract the code was already breaking. Check whether the code is actually wrong before deciding it is a
  false positive. A rule that fires on a common pattern is not a false positive because the pattern is common.
- Before suppressing anything, do the cheap check: is the construct needed at all? A subclass that only narrows field
  types, an inheritance that no caller relies on, an unparameterized generic, a `bytes`-only assumption on a value that
  may be `str`. Removing the construct is usually the fix.
- If a suppression is genuinely required, it is line-level, names the rule (`# ty: ignore[rule-name]`,
  `# type: ignore[code]`), and the chat response says why no code-level fix exists. Never a blanket ignore.

## When a suppression is acceptable

Only when the code is right and the fix is outside the repository:

- a library ships wrong or incomplete type stubs and the call is correct at runtime
- a checker bug on a construct the code needs, with no equivalent the checker accepts
- generated code (`*_pb2.py`, OpenAPI clients) that the project does not edit by hand

## Examples

```python
# ❌ BAD — hides a real Liskov violation: a writer of Operator.name may assign None
class ExportOperator(Operator):
    name: str  # type: ignore[assignment]


# ✅ GOOD — nothing passes ExportOperator where Operator is expected, so no inheritance is needed
class ExportOperator(BaseModel):
    operator_id: int = Field(validation_alias="operatorId")
    name: str


# ❌ BAD — the value may be str; the annotation lies and the ignore hides it
cache_result: bytes = await redis.get(key)  # type: ignore[assignment]

# ✅ GOOD — type what the client returns
cache_result: bytes | str | None = await redis.get(key)


# ✅ GOOD — a documented stub gap, narrowed to one line and one rule
client.hset(name=key, mapping=mapping)  # ty: ignore[no-matching-overload]  # redis-py 8.1 stubs lack this overload
```

## No `Any` Placeholders

Widening a type to `Any` is the same evasion in a different form. Do not add `typing.Any` just because the exact
Python type is not immediately known.

When a type is unclear:

- Inspect the caller, callee, schema, model, fixture, or external boundary that defines the real shape.
- Prefer precise domain types, Pydantic schemas, dataclasses, `Protocol`, `TypedDict`, type aliases, or concrete
  collection types.
- If the value is genuinely dynamic at an integration boundary, keep `Any` localized to that boundary and add a brief
  explanation of why a precise type would be misleading.
- Do not widen existing useful types to `Any` to silence type checkers or make an edit easier.

`Any` is acceptable only when it reflects real runtime uncertainty, not missing investigation.

```python
# ❌ BAD — Any because the shape was not looked up
def handle_event(payload: dict[str, Any]) -> None:
    send(payload["user_id"], payload["text"])


# ✅ GOOD — the shape the producer actually sends
class MessageEvent(TypedDict):
    user_id: int
    text: str


def handle_event(payload: MessageEvent) -> None:
    send(payload["user_id"], payload["text"])
```
