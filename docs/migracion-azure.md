# Migración de la base del generador a PostgreSQL de Azure

Mover la base del generador (hoy el contenedor `db`, PostgreSQL 15, en el servidor
`app-schedule-beta`) a la base `utbapp` de Azure, con todos sus datos. La web, la app
y los scripts usan la misma variable `DATABASE_URL` de `backend/.env`, así que al
cambiarla se mueven juntos y no quedan dos copias.

Ninguna contraseña va en el repositorio ni en este documento.

## Antes

1. **Versión de Azure.** Isaac confirma la versión de PostgreSQL de Azure (debe ser 15
   o más nueva). Con esa versión se construye el contenedor de scripts para que el
   respaldo de cada 4 horas (`backup.py`, con `pg_dump`) no falle:
   `docker compose build --build-arg PG_CLIENT_MAJOR=<versión> cron-updater initial-data`.
2. **Acceso desde el servidor.** Isaac permite en el firewall de Azure la IP pública
   del servidor del generador y confirma un nombre de host que se resuelva desde fuera
   de la red de la UTB (desde un equipo externo el nombre de TEST no resolvió). Prueba
   en el servidor, sin escribir la contraseña en el comando:
   `docker run --rm -it postgres:17-alpine psql "host=<host> dbname=utbapp user=asistencia_app sslmode=require" -c "select version();"`.
3. **Revisión en el servidor:** `bash scripts/migracion/01_previo.sh` (espacio en disco,
   versiones y filas por tabla; no cambia nada).
4. **Rama desplegable.** `feature/planificacion-opciones` (rutas de horarios, tablas
   nuevas y estos scripts) subida, revisada y fusionada.

## Ensayo en TEST

5. Volcado: `bash scripts/migracion/02_volcado.sh` deja en `~/migracion/` el
   `.sql.gz`, su sha256 y el conteo de filas.
6. Isaac carga el volcado en la base de TEST y después las tablas nuevas:
   ```bash
   gunzip -c generador_AAAAMMDD-HHMM.sql.gz | psql "host=<host test> dbname=utbapp user=asistencia_app sslmode=require"
   psql "host=<host test> dbname=utbapp user=asistencia_app sslmode=require" -f docs/sql/planificacion_opciones.sql
   ```
7. Verificación: con las variables `PGHOST`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`
   puestas en la terminal, `bash scripts/migracion/03_verificar_destino.sh conteo_origen_AAAAMMDD-HHMM.txt`.
   Debe decir «OK».

## Cambio en producción

Hacerlo a una hora con poco uso: lo que se guarde entre el volcado y el cambio se pierde.

8. Volcado definitivo: `bash scripts/migracion/02_volcado.sh`.
9. Isaac lo carga en producción, corre `docs/sql/planificacion_opciones.sql` y se
   verifica con `03_verificar_destino.sh` (paso 7, contra producción).
10. En `backend/.env` del servidor se guarda una copia del `DATABASE_URL` actual y se
   cambia por el de Azure, con `?sslmode=require` al final.
11. Reiniciar **el backend y el actualizador** (el actualizador copia las variables al
    arrancar; si no se reinicia seguiría escribiendo en la base vieja):
    ```bash
    docker compose up -d --build backend cron-updater
    ```
12. Comprobar:
    - `curl -s https://<dominio>/api/term` responde.
    - `docker compose logs --tail=50 backend cron-updater` sin errores de conexión.
    - A los 10 minutos el actualizador corrió contra Azure (`docker compose logs cron-updater`).
    - El primer respaldo (cada 4 h) aparece en `./data/snapshots`.
    - Desde la app: abrir «Arma tu horario ideal», armar un horario y ver que el
      subtítulo pasa a «Guardado».
13. El contenedor `db` viejo queda encendido unos días como respaldo; se apaga
    (`docker compose stop db`) cuando todo esté confirmado.

## Volver atrás

Restaurar el `DATABASE_URL` anterior en `backend/.env` y repetir el paso 11. Lo guardado
en Azure después del cambio no vuelve solo a la base vieja.

## Avisos

- El actualizador escribe la oferta cada 10 minutos en una base que comparte el
  servidor de asistencias: Isaac debe saberlo por la carga.
- El volcado lleva datos personales (correos de estudiantes, planes y respuestas):
  se pasa por un canal interno y se borra de `~/migracion/` y de los equipos cuando
  termine la migración.
