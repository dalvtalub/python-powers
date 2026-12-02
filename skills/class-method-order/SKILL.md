---
name: class-method-order
description: Use when adding or rearranging methods in a Python class. Order them top-down so the file reads like a book - the caller first, then the methods it calls.
---

# Class Method Order

When adding or rearranging methods in a class, order them top-down so the file reads like a book: the caller comes
first, then the methods it calls.

## Rule

- Place the **calling** method above the **called** method.
- When a method calls several helpers, put those helpers directly below it, in the order they are invoked when that
  makes the flow clearer.
- Public or entry-point methods go above the private helpers they orchestrate.
- When editing an existing class, reorder only the methods you touch or add — do not reshuffle unrelated methods.

## Example

```python
# ✅ GOOD — reads top to bottom
class ReportService:
    async def generate_report(self, report_id: str) -> Report:
        data = await self._load_data(report_id)
        return self._build_report(data)

    async def _load_data(self, report_id: str) -> RawData:
        ...

    def _build_report(self, data: RawData) -> Report:
        ...


# ❌ BAD — callee above caller, harder to follow
class ReportService:
    async def _load_data(self, report_id: str) -> RawData:
        ...

    def _build_report(self, data: RawData) -> Report:
        ...

    async def generate_report(self, report_id: str) -> Report:
        data = await self._load_data(report_id)
        return self._build_report(data)
```
