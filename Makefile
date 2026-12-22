.PHONY: env up down clean logs ps topics test lint format rebuild-order-history seed dlq consumer-groups test-integration e2e e2e-api e2e-ui

test:
	uv run pytest -q
	cd frontend && npm test

# Servis/entegrasyon testleri, altyapı (make up) zorunlu: Postgres/Kafka/Mongo testleri atlanmaz,
# altyapıya ulaşılamazsa başarısız olur. `make test` ise altyapı yoksa bu testleri atlar.
test-integration:
	REQUIRE_INFRA=1 uv run pytest -q

lint:
	uv run ruff check .
	uv run ruff format --check .
	cd frontend && npm run lint && npm run typecheck

# Uçtan uca testler: çalışan yığına (make up) gateway üzerinden gider; kendi verisini üretir.
# importlib kipi test dizinini sys.path'e eklemez; e2e yardımcı modülü (support.py) için prepend.
e2e: e2e-api e2e-ui

e2e-api:
	uv run pytest tests/e2e -q -o addopts="--import-mode=prepend"

e2e-ui:
	cd frontend && npx playwright test

format:
	uv run ruff check --fix .
	uv run ruff format .
	cd frontend && npm run format

# .env yoksa .env.example'dan üretir; her "changeme" değeri rastgele bir şifre olur.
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

# Volume'larla birlikte siler (tüm veriler gider).
clean:
	docker compose down -v --remove-orphans

logs:
	docker compose logs -f --tail=100

ps:
	docker compose ps -a

topics:
	docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --describe

# Demo verisi: 3 restoran (menüleriyle), 2 müşteri, 2 kurye. Gateway üzerinden; tekrar çalıştırılabilir.
seed:
	uv run python scripts/seed.py

# Dead letter topic'teki mesajlar, dlq.* header'larıyla (hangi consumer, neden).
dlq:
	docker compose exec -T kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 \
		--topic dead-letters --from-beginning --timeout-ms 3000 \
		--property print.headers=true --property print.timestamp=true 2>/dev/null || true

# Consumer group'lar: hangi kopya hangi partition'ı okuyor, gecikme (lag).
consumer-groups:
	docker compose exec -T kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server localhost:9092 \
		--describe --all-groups

# Order History okuma modelini Kafka'daki event'lerden baştan kurar (CQRS replay):
# servisi durdurur, Mongo koleksiyonunu siler, consumer group offset'lerini başa alır, başlatır.
# Event topic'leri süresiz saklanır (infra/kafka/create-topics.sh): replay tüm geçmişi kurar.
rebuild-order-history:
	docker compose stop order-history
	docker compose exec -T mongo sh -c 'mongosh --quiet -u root -p "$$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin order_history --eval "db.orders.drop()"'
	docker compose exec -T kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server localhost:9092 \
		--group order-history --reset-offsets --to-earliest --all-topics --execute
	docker compose up -d --wait order-history
