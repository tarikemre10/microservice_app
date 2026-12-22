# Shared image for all Python services. Build context: repo root.
#   docker build -f services/Dockerfile --build-arg SERVICE=auth .
# Based on the uv steps of full-stack-fastapi-template.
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

# Dependencies and workspace packages (fd-common and the service) go into the virtualenv. The repo
# is mounted read-only; the uv cache is kept between builds.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=.,target=/src \
    cd /src && uv sync --frozen --no-dev --no-editable --package "${SERVICE}-service"

# Migrations (if any; Order History uses MongoDB and has no Alembic) and the start script.
RUN --mount=type=bind,source=services/${SERVICE},target=/svc \
    mkdir -p /app/service && \
    if [ -f /svc/alembic.ini ]; then cp -r /svc/alembic.ini /svc/alembic /app/service/; fi
COPY services/start.sh /app/start.sh

WORKDIR /app/service
EXPOSE 8000
CMD ["/app/start.sh"]
