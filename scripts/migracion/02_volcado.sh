#!/usr/bin/env bash
# Volcado completo (esquema + datos) de la base actual del generador.
# Se corre en el servidor, desde la carpeta del repo, JUSTO antes de cambiar el DATABASE_URL:
# lo que se guarde después del volcado no llega a Azure.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p ~/migracion

fecha="$(date +%Y%m%d-%H%M)"
salida=~/migracion/generador_${fecha}.sql.gz

echo "== Volcando a ${salida}"
# --no-owner/--no-privileges: sin dueños ni permisos de esta base; en Azure las tablas
# quedan del usuario que restaura (asistencia_app).
docker exec db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-privileges' \
  | gzip > "${salida}"

echo "== Comprobando que el archivo no esté dañado"
gzip -t "${salida}"

echo "== Filas por tabla al momento del volcado -> ~/migracion/conteo_origen_${fecha}.txt"
docker exec -i db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -f -' \
  < scripts/migracion/conteo.sql > ~/migracion/conteo_origen_${fecha}.txt
cat ~/migracion/conteo_origen_${fecha}.txt

ls -lh "${salida}"
sha256sum "${salida}"
echo
echo "Pásale a Isaac el .sql.gz, su sha256 y conteo_origen_${fecha}.txt."
