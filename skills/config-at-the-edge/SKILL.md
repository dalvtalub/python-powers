---
name: config-at-the-edge
description: Use when reading environment variables, settings, secrets, or feature flags in Python, or when adding a new configuration value. Load configuration once at startup into a typed settings object, validate it, and pass the values down; never call os.getenv deep in the code.
---

# Configuration at the Edge

Configuration comes from the environment (env vars, a `.env` file in development, a secret store in production).
Read it once at startup into one typed object, fail fast when it is wrong, and pass plain values into the code that
needs them.

## One typed settings object

Use the project's existing settings class. When there is none, use `pydantic-settings`:

```python
from pydantic import PostgresDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SHOP_", env_file=".env", extra="ignore")

    database_url: PostgresDsn
    payments_api_key: SecretStr
    payments_timeout_seconds: float = 5.0
    refund_limit_eur: int = 500
```

- Every value has a type; required values have no default, so a missing one stops the app at startup with a clear
  message, not on the first request that needs it.
- Secrets are `SecretStr`, so they do not appear in `repr`, logs, or tracebacks. Read them with
  `.get_secret_value()` only where the client is built.
- Defaults are for values that are safe in every environment. No default production URL, no default password.

## Read once, pass values down

```python
# ❌ BAD — env lookups scattered through business code, parsed by hand, read on every call
def refund_limit() -> int:
    return int(os.getenv("REFUND_LIMIT", "500"))


def charge(amount: Decimal) -> None:
    client = PaymentsClient(api_key=os.environ["PAYMENTS_API_KEY"])
    if os.getenv("DRY_RUN") == "true":
        ...


# ✅ GOOD — the composition root reads settings and hands out what each part needs
def main() -> None:
    settings = Settings()
    payments = PaymentsClient(
        api_key=settings.payments_api_key.get_secret_value(),
        timeout=settings.payments_timeout_seconds,
    )
    refunds = RefundPolicy(limit_eur=settings.refund_limit_eur)
    serve(payments=payments, refunds=refunds)
```

- Only the entry point (or the framework's settings provider) constructs `Settings`. Library and domain code never
  imports it; it takes the values as arguments.
- Do not create a global `settings = Settings()` in a module that everything imports. It runs at import time, breaks
  tests that need different values, and hides which code depends on which setting.

## Environments

- One settings class for all environments; environments differ only in the values provided. No
  `if ENV == "production":` branches in code: make the behaviour a setting of its own (`email_backend`,
  `debug_sql`).
- Commit a `.env.example` with every key and a safe placeholder; never commit `.env` or real secrets. Add new keys to
  `.env.example`, the deployment config, and the README in the same change.
- Feature flags that change at runtime are not settings: they come from a flag service through an injected client.

## Tests

Build `Settings(...)` with explicit values in tests, or pass the plain values the code takes. Do not mutate
`os.environ` to configure the code under test unless the test is about loading settings.
