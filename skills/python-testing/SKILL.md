---
name: python-testing
description: Use when writing, changing, or reviewing Python tests, editing `conftest.py`, adding fixtures or mocks, or fixing a failing or flaky test. Test behaviour through the public interface, mock only what you cannot control, keep each test small and readable.
---

# Python Testing

Tests describe what the code does for its callers. They should fail when behaviour breaks and keep passing when
internals are refactored. How to run them and how pytest is configured belongs to `python-tooling`.

## Rule

- Test through the public interface: the function, class, CLI command, or HTTP endpoint callers use. Do not test
  private helpers directly; cover them through the code that calls them.
- Mock only what you cannot control: network services, third-party APIs, the clock, randomness. Prefer real
  infrastructure (a temporary directory, an in-process app client, a test database container) over fakes of your own
  code.
- One behaviour per test. Name it after that behaviour: `test_<behaviour>` for the happy path,
  `test_fail_<reason>` for an error case. Group tests of one operation in a `TestXxx` class when there are several.
- No logic in tests: no loops, branches, or `try/except` around the code under test. Use `pytest.mark.parametrize` for
  several inputs and `pytest.raises` for errors.
- Assert on the whole result when it is small (`assert result == Expected(...)`) instead of picking fields one by one,
  so a new wrong field is caught too.
- `pytest.raises` always narrows the exception type, and uses `match=` when the message carries meaning.
- Build test data with a factory or a fixture, not by copying the same literal dict into every test.
- Keep tests deterministic: inject or freeze time, seed randomness, use `tmp_path` instead of real paths, never
  `sleep` to wait for something.
- Fixtures live in the nearest `conftest.py` that covers all their users; keep the default function scope unless
  setup is expensive and the fixture is read-only.
- A failing test is a finding. Fix the code, or fix the test only when the test itself is wrong; never weaken an
  assertion, add `skip`, or loosen a tolerance to make it pass.

## Examples

```python
# ❌ BAD — tests a private helper and mocks the project's own code
def test_normalize_called(mocker):
    spy = mocker.patch("app.orders._normalize_sku")
    create_order(sku=" ab-1 ")
    spy.assert_called_once()


# ✅ GOOD — tests the behaviour the caller sees
def test_create_order_normalizes_sku():
    order = create_order(sku=" ab-1 ")

    assert order.sku == "AB-1"
```

```python
# ❌ BAD — a loop hides which input failed
def test_parse_amount():
    for raw, expected in [("1", Decimal(1)), ("2.50", Decimal("2.5"))]:
        assert parse_amount(raw) == expected


# ✅ GOOD — one reported case per input
@pytest.mark.parametrize(
    ("raw", "expected"),
    [("1", Decimal(1)), ("2.50", Decimal("2.5"))],
)
def test_parse_amount(raw: str, expected: Decimal):
    assert parse_amount(raw) == expected


def test_fail_parse_amount_not_a_number():
    with pytest.raises(ValueError, match="Invalid amount"):
        parse_amount("abc")
```

```python
# ❌ BAD — the test passes or fails depending on the day it runs
def test_subscription_expired():
    subscription = Subscription(ends_at=date(2026, 1, 1))

    assert subscription.is_expired()


# ✅ GOOD — the clock is an input
def test_subscription_expired():
    subscription = Subscription(ends_at=date(2026, 1, 1))

    assert subscription.is_expired(today=date(2026, 1, 2))
```

```python
# ❌ BAD — try/except swallows the failure the test should report
def test_fail_unknown_user(client):
    try:
        client.get_user(user_id=404)
    except NotFoundError:
        pass


# ✅ GOOD — the expected error is the assertion
def test_fail_unknown_user(client):
    with pytest.raises(NotFoundError):
        client.get_user(user_id=404)
```

## Mocking at the boundary

When an external call must be replaced, patch the name where the code under test looks it up, and replace the
smallest thing that crosses the boundary: the HTTP transport, the SDK client, the clock. Prefer passing a fake in
through a parameter or dependency override over `mock.patch` on module paths. Assert on what was sent to the
boundary only when sending it is the behaviour under test.
