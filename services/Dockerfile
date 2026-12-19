# Tüm Python servisleri için ortak imaj. Build context: repo kökü.
#   docker build -f services/Dockerfile --build-arg SERVICE=auth .
# Template'teki (full-stack-fastapi-template) uv adımlarından uyarlanmıştır.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:0.9.26 /uv /uvx /bin/

ARG SERVICE
ENV SERVICE=${SERVICE}

# Bağımlılıklar + workspace paketleri (ftgo-common ve servis) sanal ortama kurulur.
# Repo salt-okunur bağlanır; uv önbelleği build'ler arasında korunur.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=.,target=/src \
    cd /src && uv sync --frozen --no-dev --no-editable --package "${SERVICE}-service"

# Migration dosyaları ve başlangıç script'i
COPY services/${SERVICE}/alembic.ini /app/service/alembic.ini
COPY services/${SERVICE}/alembic /app/service/alembic
COPY services/start.sh /app/start.sh

WORKDIR /app/service
EXPOSE 8000
CMD ["/app/start.sh"]
