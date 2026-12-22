# Food Delivery App – Microservice-Based Food Ordering System

Term project for **BLM5126 Advanced Software Architecture**. Customers order food from restaurants,
restaurants prepare the orders and couriers deliver them. The domain follows the FTGO example
from *Microservices Patterns* (Chris Richardson).

- Plan and stages: [plan.md](plan.md)
- Analysis (scenarios, requirements, services, messaging): [docs/](docs/)
- UML diagrams (use case, domain, design, state machines, sagas, components, deployment):
  [docs/uml/](docs/uml/), sources in PlantUML, rendered with `make uml`
- Design decisions, problems and solutions (Turkish): [rapor.md](rapor.md)
- Project report (Turkish, Word + PDF): [report/](report/); video script: [report/video_senaryosu.md](report/video_senaryosu.md)

## Architecture

```
Browser ──► Traefik (API gateway: routing, ForwardAuth, rate limit, retry)
              │
              ├─ /           frontend (React, nginx)
              └─ /api/...    auth · consumer · restaurant · order · kitchen · accounting
                             delivery · order-history
                                 │
                 Postgres (database per service) · MongoDB · Redis
                                 │
                       Kafka (events, saga commands/replies, dead letters)
```

| Service | Responsibility | Storage |
|---|---|---|
| auth | Users with roles, registration, login (JWT), token verification for the gateway | Postgres |
| consumer | Customer profiles; "verify consumer" saga step | Postgres |
| restaurant | Restaurants and menus; cached reads | Postgres + Redis |
| order | Orders, saga orchestrator (Create Order, Cancel Order, Decline Order), restaurant menu replica | Postgres |
| kitchen | Tickets: create, approve, accept or decline, prepare, ready | Postgres |
| accounting | Simulated card authorization | Postgres |
| delivery | Couriers, availability, assignment and release, pickup and delivery | Postgres |
| order-history | CQRS read model of all order events | MongoDB |

Patterns used:
- **Data and transactions:** database per service, orchestration-based sagas with compensation
  and semantic locks, transactional outbox with a polling publisher, idempotent consumers.
- **Messaging:** dead letter topic.
- **Read side:** CQRS read model rebuilt by replaying Kafka events, cache-aside (Redis).
- **Gateway:** API gateway with access tokens (ForwardAuth), Docker-based service discovery.
- **Operations:** distributed tracing (OpenTelemetry + Jaeger), metrics (Prometheus + Grafana),
  health checks.

## Quick start

Requirements:
- Docker with Compose v2.
- `make` and `openssl`.
- About 3 GB of free RAM (the stack uses ~2 GB).

```bash
git clone <repo-url> microservice_app
cd microservice_app
make up      # creates .env with random secrets, builds and starts everything (~2 min the first time)
make seed    # demo restaurants, customers and couriers
```

Open http://localhost:8085 and sign in with one of the demo accounts below.

`make up` waits until every service is healthy. Kafka topics, databases and migrations are
created automatically. `make down` stops the stack; `make clean` also deletes all data.

## Demo accounts (`make seed`)

The password for every account is `Demo1234!`.

| Role | Email | Note |
|---|---|---|
| Restaurant | kebap@example.com | Davutpaşa Kebap Evi |
| Restaurant | pide@example.com | Yıldız Pide Salonu (minimum order 150 TL) |
| Restaurant | evyemekleri@example.com | Boğaz Ev Yemekleri |
| Customer | ayse@example.com, mehmet@example.com | |
| Courier | ali.kurye@example.com, zeynep.kurye@example.com | available |

Card numbers ending in `0002` are declined, which triggers the saga's compensation.

## Using the UI

Each role lands on its own screen after signing in; screens refresh every 3 seconds.

| Role | Screens |
|---|---|
| Customer | Restaurants → menu → cart → order; My orders (status, timeline, cancel) |
| Restaurant | **Kitchen:** accept a new order with a ready time, or decline it with a reason → start preparing → ready; history. **My restaurant:** create the restaurant or edit its menu |
| Courier | Go available / take a break; pick up the assigned delivery (once the restaurant marks it ready) → deliver, or release it before pickup (it goes to another courier); history |

To try all three roles together, use three browser windows (or private windows) with
ayse@example.com, kebap@example.com and zeynep.kurye@example.com. A delivery is created when the
restaurant accepts the order and goes to the available courier who has been idle the longest.

## Addresses

| Tool | Address |
|---|---|
| UI (React) | http://localhost:8085 |
| API gateway (Traefik) | http://localhost:8085/api/... |
| API docs (Swagger) per service | http://localhost:8085/api/orders/docs (likewise for other services) |
| Traefik dashboard | http://localhost:8095 |
| Kafka UI | http://localhost:8081 |
| Jaeger (tracing) | http://localhost:16686 |
| Prometheus | http://localhost:9090 |
| Grafana (no login needed) | http://localhost:3000 |
| PostgreSQL / MongoDB / Redis | localhost:15432 / 27017 / 6379 |

Ports can be changed in `.env`.

## Make targets

| Command | What it does |
|---|---|
| `make up` / `make down` / `make clean` | Start / stop / stop and delete all data |
| `make ps`, `make logs` | Container status, follow logs |
| `make seed` | Demo data (safe to rerun) |
| `make topics` | Describe Kafka topics |
| `make dlq` | Messages in the dead letter topic |
| `make consumer-groups` | Which replica reads which partition, and the lag |
| `make rebuild-order-history` | Rebuild the order history read model from Kafka events (CQRS replay) |
| `make lint` | ruff + biome + tsc |
| `make test` | Unit/service tests: pytest + vitest |
| `make test-integration` | The same Python tests against the running stack; none may be skipped |
| `make e2e` | End-to-end: API scenarios (pytest) + UI test (Playwright) |
| `make uml` | Render the UML diagrams (`docs/uml/*.puml` → `docs/uml/png/`, PlantUML in Docker) |

## Tests

Requirements:
- [uv](https://docs.astral.sh/uv/) for the Python tests.
- Node.js 22 for the frontend.

Frontend dependencies and the Playwright browser are installed automatically on first use.

```bash
make lint
make test               # tests needing Postgres/Kafka/Mongo are skipped if the stack is down
make up
make test-integration   # 277 Python tests against real Postgres, Kafka and MongoDB
make e2e                # happy path, compensation, semantic lock, decline, courier release, CQRS,
                        # authorization + UI flow
```

End-to-end runs create their own users and restaurant, so they can be repeated. The seed couriers
are put on a break during a run and restored afterwards.

**CI:** [.github/workflows/ci.yml](.github/workflows/ci.yml) runs lint and unit tests on every
push, then integration and end-to-end tests on a fresh compose stack. Service logs and the
Playwright report are uploaded as artifacts on failure.

## Observability

- **Follow one order:** every API response has an `X-Request-ID` header. Find the `trace_id` in the
  logs with it, then open the trace in Jaeger. The gateway, auth, every saga step and the events
  appear in a single trace:

  ```bash
  docker compose logs order | grep <X-Request-ID>
  # then open http://localhost:16686/trace/<trace_id>
  ```

- **Metrics:** the "Food Delivery – Servisler" dashboard on the Grafana home page. The Grafana
  admin password is `GRAFANA_ADMIN_PASSWORD` in `.env`.
- Details: [docs/messaging.md §8](docs/messaging.md).

## Scaling

```bash
docker compose up -d --scale order=2 --scale kitchen=2 --wait
make consumer-groups   # partitions are shared between the replicas
```

What to look at:
- **Traefik dashboard:** shows two servers under Services → order.
- **Prometheus:** scrapes each replica as a separate target.
- **Failover:** if a replica is stopped (`docker stop fooddelivery-order-2`), the gateway's retry
  and health checks send requests to the other one.
- **Locks:** the outbox publisher, the saga timeout watcher and courier assignment are guarded by
  database locks across replicas.

To go back to single replicas, pass `--scale order=1 --scale kitchen=1`.

## Troubleshooting

- **Services keep restarting with `password authentication failed`:** the database users were
  created with the passwords of an earlier `.env`. This happens if `.env` was deleted or
  regenerated while the data volumes still exist. Run `make clean && make up && make seed`
  (this deletes all data).
- **A port is already in use:** change the port in `.env` (e.g. `GATEWAY_PORT`), then `make up`.
- **The first order right after `make seed` returns 404:** the Order service receives restaurant
  menus through events, which take a moment to arrive. Wait a second and try again.

## Project structure

```
services/<name>/
  src/<name>_service/
    api.py        HTTP endpoints only: validation, calling service.py, error → status code
    schemas.py    Pydantic request/response models and ORM → response converters
    service.py    workflows and transactions; knows nothing about HTTP
    domain.py     pure business rules and state machines (where needed)
    models.py     SQLAlchemy models
    handlers.py   Kafka message handlers (events and saga commands)
    saga/, assignment.py, projections.py, cache.py ...   service-specific parts
  alembic/        database migrations (run on container start)
  tests/
libs/common/      shared microservice chassis (fd_common): config, DB, logging, tracing, metrics,
                  health, security headers, messaging (envelope, outbox, publisher, consumer)
frontend/         React UI (Vite, TanStack Router/Query, Tailwind, shadcn/ui)
infra/            Kafka topics, DB init, Traefik middlewares, Prometheus, Grafana
tests/e2e/        end-to-end API tests through the gateway
scripts/seed.py   demo data
docs/             analysis documents (docs/uml/: PlantUML sources and PNGs)
report/           project report (.docx, .pdf), its generator script and the video script
```

## Credits

Parts of this project are adapted from
[full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template)
(MIT License, © Sebastián Ramírez). See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

The template is a monolith, so it was used as a starting point for the microservice chassis, not
as the application itself.

Adapted from the template:
- **Backend:** settings structure, the Alembic setup, the uv steps of the Dockerfile, the
  "migrate, then start" logic (`services/start.sh`), and password hashing / JWT
  (`services/auth/.../security.py`).
- **Frontend:** Vite/TypeScript/Biome configuration, the `components/ui` (shadcn/ui) components,
  sidebar, auth layout, theme and toasts.

Written for this project:
- All eight services and their domain logic.
- The shared chassis (messaging, outbox, idempotent consumer, DLQ, tracing, metrics).
- The saga framework, the CQRS read model and gateway configuration.
- The API client, cart, role routing and all pages of the UI.
- All tests and CI.
