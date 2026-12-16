---
name: docker-compose
description: Use when writing or changing compose.yaml, docker-compose.yml, or a compose override file for local development or tests of a Python service. Pinned images, health-checked dependencies, no secrets in the file, named volumes, and a dev override kept separate from the base.
---

# Docker Compose

Compose describes the local environment: the app, its database, cache, and queue. It should start with one command
on a fresh checkout and behave the same on every machine.

## Template

```yaml
services:
  app:
    build: .
    env_file: .env
    ports:
      - "127.0.0.1:8000:8000"
    depends_on:
      db:
        condition: service_healthy
      migrate:
        condition: service_completed_successfully

  migrate:
    build: .
    command: ["alembic", "upgrade", "head"]
    env_file: .env
    depends_on:
      db:
        condition: service_healthy

  db:
    image: postgres:17.2
    environment:
      POSTGRES_USER: shop
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD in .env}
      POSTGRES_DB: shop
    volumes:
      - db-data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U shop -d shop"]
      interval: 5s
      timeout: 3s
      retries: 10

volumes:
  db-data:
```

## Rules

- **File name**: `compose.yaml` for new projects; keep the existing name in old ones. No top-level `version:` key;
  it is obsolete.
- **Images**: pin a version tag (`postgres:17.2`, `redis:7.4`), never `latest`. Match the versions production runs.
- **Start order**: `depends_on` with `condition: service_healthy` for dependencies that have a health check, and
  `service_completed_successfully` for one-off jobs like migrations. A bare `depends_on` list only waits for the
  container to start, not for the database to accept connections.
- **Secrets**: no real passwords, tokens, or keys in the compose file. Use `env_file: .env` (git-ignored, with a
  committed `.env.example`) or `${VAR:?message}` interpolation so a missing value fails loudly.
- **Ports**: publish only what you need to reach from the host, and bind to `127.0.0.1` so the database is not open
  to the network. Services talk to each other by service name (`db:5432`) on the default network.
- **Data**: named volumes for database data; bind mounts only for source code in development.
- **One concern per service**: migrations, workers, and the scheduler are separate services using the same image
  with a different `command`, not extra processes inside the app container.

## Development overrides

Keep the base file close to production and put development conveniences in `compose.override.yaml`, which Compose
merges automatically:

```yaml
services:
  app:
    build:
      target: builder
    command: ["uvicorn", "shop.main:app", "--host", "0.0.0.0", "--reload"]
    volumes:
      - ./src:/app/src
    environment:
      LOG_FORMAT: console
```

Or use `develop.watch` for file sync instead of bind mounts. Test-only services (a fake SMTP server, a stub API) go
in a profile: `profiles: ["test"]`.

## Commands

Document the commands in the README and use the same ones yourself:

```bash
docker compose up --build --wait
docker compose run --rm app pytest
docker compose down
```

Validate the file after editing with `docker compose config --quiet`.
