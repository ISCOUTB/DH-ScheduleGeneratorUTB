--
-- PostgreSQL database dump
--

-- Dumped from database version 17.5
-- Dumped by pg_dump version 17.5

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: clase_id_seq; Type: SEQUENCE; Schema: public; Owner: pg_database_owner
--

CREATE SEQUENCE public.clase_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.clase_id_seq OWNER TO pg_database_owner;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: clase; Type: TABLE; Schema: public; Owner: pg_database_owner
--

CREATE TABLE public.clase (
    nrc integer NOT NULL,
    horainicio time without time zone NOT NULL,
    horafinal time without time zone NOT NULL,
    aula character varying,
    dia character varying NOT NULL,
    id integer DEFAULT nextval('public.clase_id_seq'::regclass) NOT NULL
);


ALTER TABLE public.clase OWNER TO pg_database_owner;

--
-- Name: curso; Type: TABLE; Schema: public; Owner: pg_database_owner
--

CREATE TABLE public.curso (
    nrc integer NOT NULL,
    tipo character varying NOT NULL,
    codigomateria character varying NOT NULL,
    profesorid character varying,
    nrcteorico integer,
    groupid integer,
    campus character varying,
    cuposdisponibles integer,
    cupostotales integer,
    nombremateria character varying NOT NULL
);


ALTER TABLE public.curso OWNER TO pg_database_owner;

--
-- Name: materia; Type: TABLE; Schema: public; Owner: pg_database_owner
--

CREATE TABLE public.materia (
    codigomateria character varying NOT NULL,
    -- Decimal: Banner publica materias de créditos fraccionarios (ej. 0.5).
    -- Con INTEGER, Postgres redondeaba el valor al insertar (0.5 -> 0).
    creditos numeric(4,2) NOT NULL,
    nombre character varying NOT NULL
);


ALTER TABLE public.materia OWNER TO pg_database_owner;

--
-- Name: profesor; Type: TABLE; Schema: public; Owner: pg_database_owner
--

CREATE TABLE public.profesor (
    bannerid character varying NOT NULL,
    nombre character varying NOT NULL
);


ALTER TABLE public.profesor OWNER TO pg_database_owner;

--
-- Name: clase clase_pkey; Type: CONSTRAINT; Schema: public; Owner: pg_database_owner
--

ALTER TABLE ONLY public.clase
    ADD CONSTRAINT clase_pkey PRIMARY KEY (id);


--
-- Name: curso curso_pkey; Type: CONSTRAINT; Schema: public; Owner: pg_database_owner
--

ALTER TABLE ONLY public.curso
    ADD CONSTRAINT curso_pkey PRIMARY KEY (nrc);


--
-- Name: materia materia_pkey; Type: CONSTRAINT; Schema: public; Owner: pg_database_owner
--

ALTER TABLE ONLY public.materia
    ADD CONSTRAINT materia_pkey PRIMARY KEY (codigomateria, nombre);


--
-- Name: profesor profesor_pkey; Type: CONSTRAINT; Schema: public; Owner: pg_database_owner
--

ALTER TABLE ONLY public.profesor
    ADD CONSTRAINT profesor_pkey PRIMARY KEY (bannerid);


--
-- Name: clase clase_nrc_fkey; Type: FK CONSTRAINT; Schema: public; Owner: pg_database_owner
--

ALTER TABLE ONLY public.clase
    ADD CONSTRAINT clase_nrc_fkey FOREIGN KEY (nrc) REFERENCES public.curso(nrc);


--
-- Name: curso curso_codigomateria_fkey; Type: FK CONSTRAINT; Schema: public; Owner: pg_database_owner
--

ALTER TABLE ONLY public.curso
    ADD CONSTRAINT curso_codigomateria_fkey FOREIGN KEY (codigomateria, nombremateria) REFERENCES public.materia(codigomateria, nombre);


--
-- Name: curso curso_nrcteorico_fkey; Type: FK CONSTRAINT; Schema: public; Owner: pg_database_owner
--

ALTER TABLE ONLY public.curso
    ADD CONSTRAINT curso_nrcteorico_fkey FOREIGN KEY (nrcteorico) REFERENCES public.curso(nrc);


--
-- Name: curso curso_profesorid_fkey; Type: FK CONSTRAINT; Schema: public; Owner: pg_database_owner
--

ALTER TABLE ONLY public.curso
    ADD CONSTRAINT curso_profesorid_fkey FOREIGN KEY (profesorid) REFERENCES public.profesor(bannerid);


--
-- PostgreSQL database dump complete
--

--
-- Tabla de usuarios autenticados con Microsoft Entra ID
--

CREATE TABLE IF NOT EXISTS public.usuario (
    id SERIAL PRIMARY KEY,
    entra_id character varying NOT NULL UNIQUE,
    email character varying NOT NULL UNIQUE,
    nombre character varying,
    created_at timestamp without time zone DEFAULT NOW()
);

ALTER TABLE public.usuario OWNER TO pg_database_owner;

CREATE INDEX IF NOT EXISTS idx_usuario_entra_id ON public.usuario(entra_id);
CREATE INDEX IF NOT EXISTS idx_usuario_email ON public.usuario(email);

--
-- Tabla de registro de inicios de sesión por usuario
--

CREATE TABLE IF NOT EXISTS public.sesion_usuario (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES public.usuario(id),
    login_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
    ip_address VARCHAR(45),
    user_agent TEXT,
    tipo VARCHAR(10) DEFAULT 'login'
);

ALTER TABLE public.sesion_usuario OWNER TO pg_database_owner;

CREATE INDEX IF NOT EXISTS idx_sesion_usuario_id ON public.sesion_usuario(usuario_id);
CREATE INDEX IF NOT EXISTS idx_sesion_login_at ON public.sesion_usuario(login_at);

--
-- Tabla de horarios destacados (favoritos) por usuario
--

CREATE TABLE IF NOT EXISTS public.horario_destacado (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES public.usuario(id),
    term VARCHAR(20) NOT NULL,
    signature VARCHAR(255) NOT NULL,
    nombre VARCHAR,             -- nombre editable; si es NULL se muestra "Opción X" automático
    posicion INTEGER,           -- orden manual persistente (0-indexado por usuario+term)
    schedule_json JSONB NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
    UNIQUE (usuario_id, term, signature)
);

ALTER TABLE public.horario_destacado OWNER TO pg_database_owner;

CREATE INDEX IF NOT EXISTS idx_horario_dest_usuario ON public.horario_destacado(usuario_id);
CREATE INDEX IF NOT EXISTS idx_horario_dest_term ON public.horario_destacado(usuario_id, term);

--
-- Tabla de cursos personalizados por usuario
-- Un curso que el usuario declara (uno que ya matriculó / decidió, o una
-- variación) para que el generador arme el horario a su alrededor. Cuelga de una
-- materia existente del catálogo (FK a Materia) — por eso Materia persiste.
-- Ver docs/issues/17-07-2026-rfc-cursos-personalizados.md
--

CREATE TABLE IF NOT EXISTS public.curso_personalizado (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES public.usuario(id),
    codigomateria VARCHAR NOT NULL,
    nombremateria VARCHAR NOT NULL,
    etiqueta VARCHAR,           -- nombre visible que el usuario le da al curso (ej. "Curso Creado A")
    nrc VARCHAR,                -- opcional; si es NULL se expone uno sintético "CP{id}"
    tipo VARCHAR,
    profesor VARCHAR,
    campus VARCHAR,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    bloques JSONB NOT NULL,     -- [{"day": "Martes", "time": "08:00 - 09:50"}]
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
    FOREIGN KEY (codigomateria, nombremateria)
        REFERENCES public.materia(codigomateria, nombre)
);

ALTER TABLE public.curso_personalizado OWNER TO pg_database_owner;

CREATE INDEX IF NOT EXISTS idx_curso_pers_usuario ON public.curso_personalizado(usuario_id);

--
-- Planificación del período siguiente (HU #380 de la app móvil): la lista de
-- materias que el estudiante puede agregar y el plan de cada uno.
-- `materia_planificable` va aparte de `materia` (la oferta actual): trae también
-- las materias que no se dictan este período. Una materia que sale de la lista
-- no se borra (`activa` en falso), para no romper los planes que ya la tienen.
-- La lista se carga con scripts/cargar_lista_planificacion.py. La migración de
-- scripts/migrar_esquema.py crea lo mismo en una base existente.
--

CREATE TABLE IF NOT EXISTS public.periodo_planificacion (
    id SERIAL PRIMARY KEY,
    periodo VARCHAR(6) NOT NULL UNIQUE,     -- código de Banner, ej. 202710
    etiqueta VARCHAR NOT NULL,              -- ej. 2027-1
    version_lista VARCHAR NOT NULL,
    estado VARCHAR NOT NULL DEFAULT 'abierto'
        CHECK (estado IN ('borrador', 'abierto', 'cerrado')),
    abre TIMESTAMP WITH TIME ZONE,          -- NULL: sin fecha de apertura
    cierra TIMESTAMP WITH TIME ZONE,        -- NULL: sin fecha de cierre
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

ALTER TABLE public.periodo_planificacion OWNER TO pg_database_owner;

CREATE TABLE IF NOT EXISTS public.materia_planificable (
    id SERIAL PRIMARY KEY,
    periodo_id INTEGER NOT NULL REFERENCES public.periodo_planificacion(id) ON DELETE CASCADE,
    codigo VARCHAR NOT NULL,
    nombre VARCHAR NOT NULL,
    nombre_banner VARCHAR,
    area VARCHAR,
    creditos NUMERIC(4,2),                  -- NULL: no se conocen
    niveles JSONB NOT NULL DEFAULT '[]'::jsonb,
    programas JSONB NOT NULL DEFAULT '[]'::jsonb,
    nombre_cortado BOOLEAN NOT NULL DEFAULT FALSE,
    activa BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (periodo_id, codigo)
);

ALTER TABLE public.materia_planificable OWNER TO pg_database_owner;

-- Pares de materias equivalentes con evidencia de programa, a un solo salto
-- (el id menor primero).
CREATE TABLE IF NOT EXISTS public.equivalencia_materia (
    id SERIAL PRIMARY KEY,
    periodo_id INTEGER NOT NULL REFERENCES public.periodo_planificacion(id) ON DELETE CASCADE,
    materia_a_id INTEGER NOT NULL REFERENCES public.materia_planificable(id) ON DELETE CASCADE,
    materia_b_id INTEGER NOT NULL REFERENCES public.materia_planificable(id) ON DELETE CASCADE,
    evidencia VARCHAR,
    CHECK (materia_a_id < materia_b_id),
    UNIQUE (materia_a_id, materia_b_id)
);

ALTER TABLE public.equivalencia_materia OWNER TO pg_database_owner;

-- El plan de un estudiante para un período, con sus preferencias de horario.
-- Las preferencias son listas de valores cerrados (los de la app): jornadas
-- `morning`, `afternoon`, `night`, `noPreference`; días `Lunes` a `Sábado`;
-- motivos `work`, `internship`, `other`, `preferNotToSay`.
CREATE TABLE IF NOT EXISTS public.plan_estudiante (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES public.usuario(id) ON DELETE CASCADE,
    periodo_id INTEGER NOT NULL REFERENCES public.periodo_planificacion(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),  -- último guardado de las materias; NULL si solo respondió preferencias
    jornadas JSONB NOT NULL DEFAULT '[]'::jsonb,
    dias_libres JSONB NOT NULL DEFAULT '[]'::jsonb,
    motivos JSONB NOT NULL DEFAULT '[]'::jsonb,
    preferencias_actualizadas TIMESTAMP WITH TIME ZONE,  -- NULL: nunca respondió
    UNIQUE (usuario_id, periodo_id)
);

ALTER TABLE public.plan_estudiante OWNER TO pg_database_owner;

CREATE TABLE IF NOT EXISTS public.plan_materia (
    id SERIAL PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES public.plan_estudiante(id) ON DELETE CASCADE,
    materia_id INTEGER NOT NULL REFERENCES public.materia_planificable(id),
    posicion INTEGER NOT NULL,
    agregada TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE (plan_id, materia_id)
);

ALTER TABLE public.plan_materia OWNER TO pg_database_owner;

CREATE INDEX IF NOT EXISTS idx_materia_plan_periodo ON public.materia_planificable(periodo_id);
CREATE INDEX IF NOT EXISTS idx_plan_materia_materia ON public.plan_materia(materia_id);

-- Demanda por materia: cuántos estudiantes la planearon. No muestra conteos de
-- menos de 10 (Ley 1581 de 2012; la misma regla de la analítica de la app).
CREATE OR REPLACE VIEW public.demanda_planificacion AS
SELECT p.periodo, m.codigo, m.nombre, COUNT(DISTINCT pe.usuario_id) AS estudiantes
FROM public.plan_materia pm
JOIN public.plan_estudiante pe ON pe.id = pm.plan_id
JOIN public.materia_planificable m ON m.id = pm.materia_id
JOIN public.periodo_planificacion p ON p.id = pe.periodo_id
GROUP BY p.periodo, m.codigo, m.nombre
HAVING COUNT(DISTINCT pe.usuario_id) >= 10;

-- Preferencias de horario: cuántos estudiantes eligieron cada opción de cada
-- pregunta (`jornada`, `dia_libre`, `motivo`). La misma regla: no muestra
-- conteos de menos de 10.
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
