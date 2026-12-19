#!/bin/sh
# Template'teki prestart.sh mantığı: önce migration, sonra uygulama.
set -e

if [ -f alembic.ini ]; then
  alembic upgrade head
fi

exec uvicorn "${SERVICE}_service.main:app" \
  --host 0.0.0.0 --port 8000 \
  --no-access-log --proxy-headers --forwarded-allow-ips='*'
