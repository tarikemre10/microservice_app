.PHONY: env up down clean logs ps topics test lint format rebuild-order-history seed dlq consumer-groups test-integration e2e e2e-api e2e-ui uml

# Frontend dependencies are installed on first use and again when package-lock.json changes.
frontend/node_modules: frontend/package-lock.json
	cd frontend && npm ci --no-audit --no-fund
	@touch frontend/node_modules

test: frontend/node_modules
	uv run pytest -q
	cd frontend && npm test

# Service/integration tests against the running stack (make up): infra tests fail instead of being
# skipped when infra is unreachable. `make test` skips them.
test-integration:
	REQUIRE_INFRA=1 uv run pytest -q

lint: frontend/node_modules
	uv run ruff check .
	uv run ruff format --check .
	cd frontend && npm run lint && npm run typecheck

# End-to-end tests through the gateway against the running stack; each run creates its own data.
# Importlib mode does not add the test dir to sys.path; prepend is needed for support.py.
e2e: e2e-api e2e-ui

e2e-api:
	uv run pytest tests/e2e -q -o addopts="--import-mode=prepend"

e2e-ui: frontend/node_modules
	cd frontend && npx playwright install chromium && npx playwright test

format: frontend/node_modules
	uv run ruff check --fix .
	uv run ruff format .
	cd frontend && npm run format

# Creates .env from .env.example if missing; every "changeme" becomes a random secret.
env:
	@if [ -f .env ]; then echo ".env zaten var, dokunulmadı."; else \
		while IFS= read -r line; do \
			case "$$line" in *=changeme) echo "$${line%=changeme}=$$(openssl rand -hex 16)";; *) echo "$$line";; esac; \
		done < .env.example > .env; \
		echo ".env oluşturuldu."; fi

up: env
	docker compose up -d --build --wait

down:
	docker compose down

# Also removes volumes (all data is lost).
clean:
	docker compose down -v --remove-orphans

logs:
	docker compose logs -f --tail=100

ps:
	docker compose ps -a

topics:
	docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --describe

# Demo data: 3 restaurants with menus, 2 customers, 2 couriers. Goes through the gateway;
# rerunnable.
seed:
	uv run python scripts/seed.py

# Messages in the dead letter topic with their dlq.* headers (which consumer, why).
dlq:
	docker compose exec -T kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 \
		--topic dead-letters --from-beginning --timeout-ms 3000 \
		--property print.headers=true --property print.timestamp=true 2>/dev/null || true

# Consumer groups: partition assignment and lag.
consumer-groups:
	docker compose exec -T kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server localhost:9092 \
		--describe --all-groups

# Rebuilds the Order History read model from Kafka events (CQRS replay): stops the service, drops
# the Mongo collection, resets the consumer group offsets and starts it again. Event topics have
# infinite retention (infra/kafka/create-topics.sh), so the full history is replayed.
rebuild-order-history:
	docker compose stop order-history
	docker compose exec -T mongo sh -c 'mongosh --quiet -u root -p "$$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin order_history --eval "db.orders.drop()"'
	docker compose exec -T kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server localhost:9092 \
		--group order-history --reset-offsets --to-earliest --all-topics --execute
	docker compose up -d --wait order-history

# UML diagrams: docs/uml/*.puml -> docs/uml/png/*.png (PlantUML in Docker, no local install).
PLANTUML_IMAGE := plantuml/plantuml:1.2025.10
uml:
	docker run --rm -u $$(id -u):$$(id -g) -v "$(CURDIR)/docs/uml":/data -w /data $(PLANTUML_IMAGE) \
		-tpng -o png -failfast2 *.puml
