#!/bin/bash
# Database per service: a separate database and a user allowed only on it. Postgres runs this only
# on first start (empty volume).
set -euo pipefail

for svc in $SERVICE_DATABASES; do
  var="${svc^^}_DB_PASSWORD"
  password="${!var}"
  echo "Creating database and user: $svc"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
       -v svc="$svc" -v pwd="$password" <<'EOSQL'
CREATE USER :"svc" WITH PASSWORD :'pwd';
CREATE DATABASE :"svc" OWNER :"svc";
REVOKE ALL ON DATABASE :"svc" FROM PUBLIC;
EOSQL
done
