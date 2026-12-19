.PHONY: env up down clean logs ps topics test lint format

test:
	uv run pytest -q

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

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
