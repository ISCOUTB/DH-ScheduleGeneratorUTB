# migrar_esquema.py
"""Migraciones de esquema idempotentes para bases de datos ya creadas.

`init.sql` solo lo ejecuta Postgres cuando el volumen de datos está vacío, así
que un cambio de esquema nunca llega por sí solo a una base existente (la de
producción). Este módulo aplica esos cambios en cada corrida del ETL.

Cada migración debe ser idempotente: comprueba el estado actual y no hace nada
si ya está aplicada.
"""
import psycopg
from config import get_connection


def _tipo_columna(cursor: psycopg.Cursor, tabla: str, columna: str) -> str | None:
    """Tipo de dato actual de una columna, o None si no existe."""
    cursor.execute(
        """
        SELECT data_type FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s AND column_name = %s
        """,
        (tabla, columna),
    )
    fila = cursor.fetchone()
    return fila[0] if fila else None


def _migrar_creditos_decimales(conn: psycopg.Connection) -> None:
    """`Materia.Creditos`: INTEGER -> NUMERIC(4,2).

    Banner publica materias con créditos fraccionarios (ej. 0.5). Con la columna
    en INTEGER, Postgres redondeaba al insertar (0.5 -> 0) y la app mostraba
    esas materias con 0 créditos.
    """
    cursor = conn.cursor()
    try:
        tipo = _tipo_columna(cursor, "materia", "creditos")
        if tipo is None or tipo == "numeric":
            return  # Tabla aún no creada, o migración ya aplicada.

        print(f"Migrando Materia.Creditos ({tipo} -> numeric(4,2))...")
        cursor.execute(
            "ALTER TABLE public.materia ALTER COLUMN creditos TYPE numeric(4,2)"
        )
        conn.commit()
        print("Migración aplicada: los créditos decimales ya no se redondean.")
    finally:
        cursor.close()


def _crear_tabla_curso_personalizado(conn: psycopg.Connection) -> None:
    """Crea `curso_personalizado` si no existe (cursos personalizados por usuario).

    `init.sql` solo corre en bases vacías; en la de producción esta tabla llega
    por esta migración. Idempotente vía `CREATE TABLE IF NOT EXISTS`.
    """
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS public.curso_personalizado (
                id SERIAL PRIMARY KEY,
                usuario_id INTEGER NOT NULL REFERENCES public.usuario(id),
                codigomateria VARCHAR NOT NULL,
                nombremateria VARCHAR NOT NULL,
                etiqueta VARCHAR,
                nrc VARCHAR,
                tipo VARCHAR,
                profesor VARCHAR,
                campus VARCHAR,
                activo BOOLEAN NOT NULL DEFAULT TRUE,
                bloques JSONB NOT NULL,
                created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
                FOREIGN KEY (codigomateria, nombremateria)
                    REFERENCES public.materia(codigomateria, nombre)
            )
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_curso_pers_usuario "
            "ON public.curso_personalizado(usuario_id)"
        )
        conn.commit()
    finally:
        cursor.close()


def _agregar_etiqueta_curso_personalizado(conn: psycopg.Connection) -> None:
    """Agrega la columna `etiqueta` a `curso_personalizado` si falta.

    En tablas ya creadas (prod), `CREATE TABLE IF NOT EXISTS` no altera nada, así
    que la columna nueva llega por este `ADD COLUMN IF NOT EXISTS`. Idempotente.
    """
    cursor = conn.cursor()
    try:
        cursor.execute(
            "ALTER TABLE public.curso_personalizado "
            "ADD COLUMN IF NOT EXISTS etiqueta VARCHAR"
        )
        conn.commit()
    finally:
        cursor.close()


def _agregar_nombre_posicion_favoritos(conn: psycopg.Connection) -> None:
    """Agrega `nombre` y `posicion` a `horario_destacado` si faltan, y backfillea
    `posicion` desde `created_at` para las filas existentes.

    Permite nombrar y reordenar manualmente los destacados con persistencia. Los
    favoritos viejos arrancan con un orden coherente (el de creación) y sin
    nombre (se muestran como "Opción X"). Idempotente.
    """
    cursor = conn.cursor()
    try:
        cursor.execute(
            "ALTER TABLE public.horario_destacado ADD COLUMN IF NOT EXISTS nombre VARCHAR"
        )
        cursor.execute(
            "ALTER TABLE public.horario_destacado ADD COLUMN IF NOT EXISTS posicion INTEGER"
        )
        # Backfill: numera 0..N por usuario+term según fecha de creación, solo las
        # filas que aún no tienen posición.
        cursor.execute(
            """
            UPDATE public.horario_destacado h
            SET posicion = sub.rn
            FROM (
                SELECT id, ROW_NUMBER() OVER (
                    PARTITION BY usuario_id, term ORDER BY created_at, id
                ) - 1 AS rn
                FROM public.horario_destacado
                WHERE posicion IS NULL
            ) sub
            WHERE h.id = sub.id AND h.posicion IS NULL
            """
        )
        conn.commit()
    finally:
        cursor.close()


# Lo mismo que la sección «Planificación del período siguiente» de init.sql
# (tests/test_planificacion_esquema.py comprueba que las columnas coincidan).
_DDL_PLANIFICACION = """
CREATE TABLE IF NOT EXISTS public.periodo_planificacion (
    id SERIAL PRIMARY KEY,
    periodo VARCHAR(6) NOT NULL UNIQUE,
    etiqueta VARCHAR NOT NULL,
    version_lista VARCHAR NOT NULL,
    estado VARCHAR NOT NULL DEFAULT 'abierto'
        CHECK (estado IN ('borrador', 'abierto', 'cerrado')),
    abre TIMESTAMP WITH TIME ZONE,
    cierra TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.materia_planificable (
    id SERIAL PRIMARY KEY,
    periodo_id INTEGER NOT NULL REFERENCES public.periodo_planificacion(id) ON DELETE CASCADE,
    codigo VARCHAR NOT NULL,
    nombre VARCHAR NOT NULL,
    nombre_banner VARCHAR,
    area VARCHAR,
    creditos NUMERIC(4,2),
    niveles JSONB NOT NULL DEFAULT '[]'::jsonb,
    programas JSONB NOT NULL DEFAULT '[]'::jsonb,
    nombre_cortado BOOLEAN NOT NULL DEFAULT FALSE,
    activa BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (periodo_id, codigo)
);

CREATE TABLE IF NOT EXISTS public.equivalencia_materia (
    id SERIAL PRIMARY KEY,
    periodo_id INTEGER NOT NULL REFERENCES public.periodo_planificacion(id) ON DELETE CASCADE,
    materia_a_id INTEGER NOT NULL REFERENCES public.materia_planificable(id) ON DELETE CASCADE,
    materia_b_id INTEGER NOT NULL REFERENCES public.materia_planificable(id) ON DELETE CASCADE,
    evidencia VARCHAR,
    CHECK (materia_a_id < materia_b_id),
    UNIQUE (materia_a_id, materia_b_id)
);

CREATE TABLE IF NOT EXISTS public.plan_estudiante (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES public.usuario(id) ON DELETE CASCADE,
    periodo_id INTEGER NOT NULL REFERENCES public.periodo_planificacion(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    jornadas JSONB NOT NULL DEFAULT '[]'::jsonb,
    dias_libres JSONB NOT NULL DEFAULT '[]'::jsonb,
    motivos JSONB NOT NULL DEFAULT '[]'::jsonb,
    preferencias_actualizadas TIMESTAMP WITH TIME ZONE,
    UNIQUE (usuario_id, periodo_id)
);

CREATE TABLE IF NOT EXISTS public.plan_materia (
    id SERIAL PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES public.plan_estudiante(id) ON DELETE CASCADE,
    materia_id INTEGER NOT NULL REFERENCES public.materia_planificable(id),
    posicion INTEGER NOT NULL,
    agregada TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE (plan_id, materia_id)
);

CREATE INDEX IF NOT EXISTS idx_materia_plan_periodo ON public.materia_planificable(periodo_id);
CREATE INDEX IF NOT EXISTS idx_plan_materia_materia ON public.plan_materia(materia_id);

-- Una base con las tablas de la primera versión (sin preferencias y con las
-- fechas sin zona horaria) se pone al día sin tocar sus datos: las fechas se
-- leen en la zona de la sesión, la misma con la que NOW() las escribió.
ALTER TABLE public.plan_estudiante
    ADD COLUMN IF NOT EXISTS jornadas JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS dias_libres JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS motivos JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS preferencias_actualizadas TIMESTAMP WITH TIME ZONE;

DO $$
DECLARE c RECORD;
BEGIN
    FOR c IN
        SELECT table_name, column_name FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name IN ('periodo_planificacion', 'plan_estudiante', 'plan_materia')
          AND column_name IN ('created_at', 'updated_at', 'agregada', 'abre', 'cierra')
          AND data_type = 'timestamp without time zone'
    LOOP
        EXECUTE format(
            'ALTER TABLE public.%I ALTER COLUMN %I TYPE TIMESTAMP WITH TIME ZONE',
            c.table_name, c.column_name
        );
    END LOOP;
END $$;

CREATE OR REPLACE VIEW public.demanda_planificacion AS
SELECT p.periodo, m.codigo, m.nombre, COUNT(DISTINCT pe.usuario_id) AS estudiantes
FROM public.plan_materia pm
JOIN public.plan_estudiante pe ON pe.id = pm.plan_id
JOIN public.materia_planificable m ON m.id = pm.materia_id
JOIN public.periodo_planificacion p ON p.id = pe.periodo_id
GROUP BY p.periodo, m.codigo, m.nombre
HAVING COUNT(DISTINCT pe.usuario_id) >= 10;

CREATE OR REPLACE VIEW public.preferencias_planificacion AS
SELECT p.periodo, r.pregunta, r.valor, COUNT(DISTINCT pe.usuario_id) AS estudiantes
FROM public.plan_estudiante pe
JOIN public.periodo_planificacion p ON p.id = pe.periodo_id
CROSS JOIN LATERAL (
    SELECT 'jornada'::text AS pregunta, j.valor FROM jsonb_array_elements_text(pe.jornadas) AS j(valor)
    UNION ALL
    SELECT 'dia_libre'::text, d.valor FROM jsonb_array_elements_text(pe.dias_libres) AS d(valor)
    UNION ALL
    SELECT 'motivo'::text, m.valor FROM jsonb_array_elements_text(pe.motivos) AS m(valor)
) r
GROUP BY p.periodo, r.pregunta, r.valor
HAVING COUNT(DISTINCT pe.usuario_id) >= 10;
"""


# Los horarios («opciones») de cada plan. Lo mismo que la sección «Horarios» de
# init.sql, sin los OWNER (la migración corre con el rol de la aplicación).
_DDL_OPCIONES = """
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

CREATE UNIQUE INDEX IF NOT EXISTS uq_opcion_horario_preferida
    ON public.opcion_horario(plan_id) WHERE preferida;

CREATE TABLE IF NOT EXISTS public.opcion_materia (
    opcion INTEGER NOT NULL REFERENCES public.opcion_horario(id) ON DELETE CASCADE,
    materia_id INTEGER NOT NULL REFERENCES public.materia_planificable(id),
    posicion SMALLINT NOT NULL,
    PRIMARY KEY (opcion, materia_id)
);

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

CREATE INDEX IF NOT EXISTS idx_opcion_materia_materia ON public.opcion_materia(materia_id);
CREATE INDEX IF NOT EXISTS idx_opcion_clase_materia ON public.opcion_clase(materia_id);
"""


def _crear_tablas_planificacion(conn: psycopg.Connection) -> None:
    """Crea las tablas de la planificación del período siguiente si no existen
    (HU #380 de la app): la lista de materias, sus equivalencias y el plan de
    cada estudiante con sus preferencias de horario, más las vistas de demanda
    y de preferencias (solo conteos de 10 o más).

    `init.sql` solo corre en bases vacías; en la de producción llegan por esta
    migración. Idempotente: `IF NOT EXISTS` y `CREATE OR REPLACE VIEW`; una
    base con la primera versión de estas tablas recibe las columnas que le
    faltan y las fechas con zona horaria.
    """
    cursor = conn.cursor()
    try:
        cursor.execute(_DDL_PLANIFICACION)
        cursor.execute(_DDL_OPCIONES)
        conn.commit()
    finally:
        cursor.close()


def aplicar_migraciones() -> None:
    """Aplica todas las migraciones pendientes. Seguro de ejecutar siempre."""
    conn = get_connection()
    try:
        _migrar_creditos_decimales(conn)
        _crear_tabla_curso_personalizado(conn)
        _agregar_etiqueta_curso_personalizado(conn)
        _agregar_nombre_posicion_favoritos(conn)
        _crear_tablas_planificacion(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    aplicar_migraciones()
