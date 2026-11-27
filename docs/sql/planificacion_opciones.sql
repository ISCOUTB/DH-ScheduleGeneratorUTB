-- Horarios («opciones») de la planificación: tablas nuevas, para correr una vez
-- en una base existente (el DBA). Solo crea las tablas de abajo; no toca datos
-- ni las tablas de la planificación que ya existen (necesita `plan_estudiante`
-- y `materia_planificable`). Idempotente: se puede correr dos veces.
-- Los OWNER van a pg_database_owner como en backend/init.sql.
--
-- psql "$DATABASE_URL" -f docs/sql/planificacion_opciones.sql

BEGIN;

-- Horarios («opciones») que el estudiante arma para un período (la app móvil,
-- sección 10 de su solicitud de cambio): hasta 5 por plan, uno preferido, cada
-- uno con sus materias y sus clases (bloques de día y hora, lunes a sábado de
-- 7:00 a 21:00). `por_que` es texto libre y personal: no hay vista agregada de
-- él (Ley 1581 de 2012).
CREATE TABLE IF NOT EXISTS public.opcion_horario (
    id SERIAL PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES public.plan_estudiante(id) ON DELETE CASCADE,
    opcion_id VARCHAR(64) NOT NULL,  -- id que genera la app
    posicion SMALLINT NOT NULL CHECK (posicion BETWEEN 0 AND 4),
    preferida BOOLEAN NOT NULL DEFAULT FALSE,
    por_que VARCHAR(300),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE (plan_id, opcion_id),
    UNIQUE (plan_id, posicion)
);

ALTER TABLE public.opcion_horario OWNER TO pg_database_owner;

CREATE UNIQUE INDEX IF NOT EXISTS uq_opcion_horario_preferida
    ON public.opcion_horario(plan_id) WHERE preferida;

CREATE TABLE IF NOT EXISTS public.opcion_materia (
    opcion INTEGER NOT NULL REFERENCES public.opcion_horario(id) ON DELETE CASCADE,
    materia_id INTEGER NOT NULL REFERENCES public.materia_planificable(id),
    posicion SMALLINT NOT NULL,
    PRIMARY KEY (opcion, materia_id)
);

ALTER TABLE public.opcion_materia OWNER TO pg_database_owner;

CREATE TABLE IF NOT EXISTS public.opcion_clase (
    id SERIAL PRIMARY KEY,
    opcion INTEGER NOT NULL REFERENCES public.opcion_horario(id) ON DELETE CASCADE,
    materia_id INTEGER NOT NULL REFERENCES public.materia_planificable(id),
    tipo VARCHAR(6) NOT NULL CHECK (tipo IN ('theory', 'lab')),
    dia SMALLINT NOT NULL CHECK (dia BETWEEN 1 AND 6),  -- 1 lunes … 6 sábado
    hora_inicio SMALLINT NOT NULL CHECK (hora_inicio BETWEEN 7 AND 20),
    horas SMALLINT NOT NULL CHECK (horas >= 1),
    CHECK (hora_inicio + horas <= 21),
    UNIQUE (opcion, dia, hora_inicio)
);

ALTER TABLE public.opcion_clase OWNER TO pg_database_owner;

CREATE INDEX IF NOT EXISTS idx_opcion_materia_materia ON public.opcion_materia(materia_id);
CREATE INDEX IF NOT EXISTS idx_opcion_clase_materia ON public.opcion_clase(materia_id);

COMMIT;

-- Reversa (borra los horarios guardados; las materias y los planes no se tocan):
-- BEGIN;
-- DROP TABLE IF EXISTS public.opcion_clase;
-- DROP TABLE IF EXISTS public.opcion_materia;
-- DROP TABLE IF EXISTS public.opcion_horario;
-- COMMIT;
