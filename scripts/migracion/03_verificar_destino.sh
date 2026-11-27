#!/usr/bin/env bash
# Compara las filas por tabla de la base de Azure con las del volcado.
# Uso: ./03_verificar_destino.sh conteo_origen_AAAAMMDD-HHMM.txt
# La conexión se toma de las variables estándar de libpq, que pone quien lo corre
# (nunca escritas en este archivo): PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD,
# y PGSSLMODE=require.
set -euo pipefail
origen="${1:?Pasa el archivo conteo_origen_*.txt del volcado}"
: "${PGHOST:?Falta PGHOST}" "${PGDATABASE:?Falta PGDATABASE}" "${PGUSER:?Falta PGUSER}"
export PGSSLMODE="${PGSSLMODE:-require}"

destino="conteo_destino_$(date +%Y%m%d-%H%M).txt"
psql -At -f "$(dirname "$0")/conteo.sql" > "${destino}"

# El destino tiene además las tablas nuevas de horarios (opcion_*), vacías.
if diff <(grep -v '^opcion_' "${destino}") <(grep -v '^opcion_' "${origen}"); then
  echo "OK: las filas por tabla coinciden con el volcado."
else
  echo "DIFERENCIAS: revisar antes de cambiar el DATABASE_URL." >&2
  exit 1
fi
grep '^opcion_' "${destino}" || echo "Ojo: faltan las tablas opcion_* (correr docs/sql/planificacion_opciones.sql)."
