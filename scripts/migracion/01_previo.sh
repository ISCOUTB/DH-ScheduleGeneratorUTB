#!/usr/bin/env bash
# Revisión previa a la migración. Se corre en el servidor, desde la carpeta del repo.
# No cambia nada: solo mira espacio, versiones y cuántas filas hay.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p ~/migracion

echo "== Espacio en disco (el volcado comprimido necesita poco, pero el disco estaba al 91 %)"
df -h / | tail -1

echo "== Postgres de la base actual (contenedor db)"
docker exec db postgres --version

echo "== pg_dump del contenedor de scripts (lo usa backup.py cada 4 h)"
docker compose exec -T cron-updater pg_dump --version

echo "== Filas por tabla en la base actual -> ~/migracion/conteo_origen_previo.txt"
docker exec -i db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -f -' \
  < scripts/migracion/conteo.sql | tee ~/migracion/conteo_origen_previo.txt

echo
echo "Listo. El pg_dump de scripts debe ser de la misma versión mayor que el Postgres de Azure, o más nueva."
