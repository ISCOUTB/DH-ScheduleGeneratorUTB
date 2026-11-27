"""
Esquema de la planificación del período siguiente (HU #380 de la app): la
lista de materias que el estudiante puede agregar y el plan de cada uno.

- `init.sql` (base nueva) y la migración de `migrar_esquema.py` (producción)
  crean lo mismo, y la migración se puede correr dos veces;
- una materia de la lista es única por período; un plan, por estudiante y
  período; una materia, una sola vez por plan;
- borrar la cuenta borra sus planes;
- las fechas de la planificación llevan zona horaria;
- el plan guarda las preferencias (jornadas, días libres y motivos, vacías
  por defecto) y cuándo se respondieron (NULL si nunca);
- las vistas de demanda y de preferencias no muestran conteos de menos de 10
  estudiantes;
- los horarios («opciones») de cada plan: hasta 5 por plan y uno solo
  preferido, sus materias y sus clases (lunes a sábado, de 7:00 a 21:00, sin
  repetir el mismo inicio); `init.sql` y la migración los crean igual, y la
  migración se puede correr dos veces; no hay vista que agregue el porqué.

Necesita un PostgreSQL de prueba en `DH_TEST_DATABASE_URL` (fixture `bd` de
conftest.py); sin la variable, se omiten.
"""
import importlib

import pytest

from conftest import RAIZ, URL_PRUEBA as URL

psycopg = pytest.importorskip("psycopg")

TABLAS = [
    "equivalencia_materia",
    "materia_planificable",
    "opcion_clase",
    "opcion_horario",
    "opcion_materia",
    "periodo_planificacion",
    "plan_estudiante",
    "plan_materia",
]
TABLAS_OPCIONES = ["opcion_clase", "opcion_materia", "opcion_horario"]


@pytest.fixture
def conn(bd):
    return bd


def _columnas(c):
    return c.execute(
        """
        SELECT table_name, column_name, data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = ANY(%s)
        ORDER BY table_name, column_name
        """,
        (TABLAS,),
    ).fetchall()


def _migrar(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", URL)
    monkeypatch.syspath_prepend(str(RAIZ / "backend" / "scripts"))
    import config
    import migrar_esquema

    importlib.reload(config)
    importlib.reload(migrar_esquema)
    migrar_esquema.aplicar_migraciones()


def _usuario(c, n):
    return c.execute(
        "INSERT INTO usuario (entra_id, email) VALUES (%s, %s) RETURNING id",
        (f"oid-{n}", f"e{n}@utb.edu.co"),
    ).fetchone()[0]


def _periodo(c):
    return c.execute(
        "INSERT INTO periodo_planificacion (periodo, etiqueta, version_lista) "
        "VALUES ('202710', '2027-1', 'pruebas') RETURNING id"
    ).fetchone()[0]


def _materia(c, periodo_id, codigo):
    return c.execute(
        "INSERT INTO materia_planificable (periodo_id, codigo, nombre) "
        "VALUES (%s, %s, %s) RETURNING id",
        (periodo_id, codigo, f"Materia {codigo}"),
    ).fetchone()[0]


def _plan(c, usuario_id, periodo_id, materias):
    plan_id = c.execute(
        "INSERT INTO plan_estudiante (usuario_id, periodo_id) VALUES (%s, %s) RETURNING id",
        (usuario_id, periodo_id),
    ).fetchone()[0]
    for posicion, materia_id in enumerate(materias):
        c.execute(
            "INSERT INTO plan_materia (plan_id, materia_id, posicion) VALUES (%s, %s, %s)",
            (plan_id, materia_id, posicion),
        )
    return plan_id


def test_init_sql_crea_las_tablas_y_la_vista(conn):
    tablas = {
        r[0]
        for r in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchall()
    }
    assert set(TABLAS) <= tablas
    assert {"demanda_planificacion", "preferencias_planificacion"} <= tablas  # las vistas


def test_las_fechas_llevan_zona_horaria(conn):
    tipos = {
        (tabla, columna): tipo
        for tabla, columna, tipo, _, _ in _columnas(conn)
        if columna in ("created_at", "updated_at", "agregada", "abre", "cierra", "preferencias_actualizadas")
    }
    assert tipos == {
        ("periodo_planificacion", "abre"): "timestamp with time zone",
        ("periodo_planificacion", "cierra"): "timestamp with time zone",
        ("periodo_planificacion", "created_at"): "timestamp with time zone",
        ("periodo_planificacion", "updated_at"): "timestamp with time zone",
        ("plan_estudiante", "created_at"): "timestamp with time zone",
        ("plan_estudiante", "updated_at"): "timestamp with time zone",
        ("plan_estudiante", "preferencias_actualizadas"): "timestamp with time zone",
        ("plan_materia", "agregada"): "timestamp with time zone",
        ("opcion_horario", "created_at"): "timestamp with time zone",
        ("opcion_horario", "updated_at"): "timestamp with time zone",
    }


def test_el_plan_guarda_las_preferencias_vacias_por_defecto(conn):
    columnas = {
        columna: (tipo, nula, defecto)
        for tabla, columna, tipo, nula, defecto in _columnas(conn)
        if tabla == "plan_estudiante"
    }
    for columna in ("jornadas", "dias_libres", "motivos"):
        assert columnas[columna] == ("jsonb", "NO", "'[]'::jsonb")
    assert columnas["preferencias_actualizadas"] == ("timestamp with time zone", "YES", None)

    periodo = _periodo(conn)
    plan = _plan(conn, _usuario(conn, 1), periodo, [])
    assert conn.execute(
        "SELECT jornadas, dias_libres, motivos, preferencias_actualizadas FROM plan_estudiante WHERE id = %s",
        (plan,),
    ).fetchone() == ([], [], [], None)


def test_la_migracion_crea_lo_mismo_que_init_sql_y_se_repite(conn, monkeypatch):
    esperado = _columnas(conn)
    # Una base de producción de antes: sin las tablas nuevas.
    conn.execute("DROP VIEW demanda_planificacion")
    conn.execute("DROP VIEW preferencias_planificacion")
    for tabla in TABLAS_OPCIONES + ["plan_materia", "plan_estudiante", "equivalencia_materia", "materia_planificable", "periodo_planificacion"]:
        conn.execute(f"DROP TABLE {tabla}")
    assert _columnas(conn) == []

    _migrar(monkeypatch)
    _migrar(monkeypatch)  # idempotente
    assert _columnas(conn) == esperado
    assert conn.execute("SELECT to_regclass('public.demanda_planificacion')").fetchone()[0]
    assert conn.execute("SELECT to_regclass('public.preferencias_planificacion')").fetchone()[0]


def test_la_migracion_pone_al_dia_las_tablas_de_la_primera_version(conn, monkeypatch):
    esperado = _columnas(conn)
    # Una base migrada con la primera versión: sin preferencias y con las
    # fechas sin zona horaria, con un plan guardado.
    conn.execute("DROP VIEW preferencias_planificacion")
    conn.execute(
        "ALTER TABLE plan_estudiante DROP COLUMN jornadas, DROP COLUMN dias_libres, "
        "DROP COLUMN motivos, DROP COLUMN preferencias_actualizadas"
    )
    for tabla, columna in [
        ("periodo_planificacion", "created_at"),
        ("periodo_planificacion", "updated_at"),
        ("plan_estudiante", "created_at"),
        ("plan_estudiante", "updated_at"),
        ("plan_materia", "agregada"),
    ]:
        conn.execute(f"ALTER TABLE {tabla} ALTER COLUMN {columna} TYPE TIMESTAMP WITHOUT TIME ZONE")
    periodo = _periodo(conn)
    materia = _materia(conn, periodo, "CBASM03A")
    plan = _plan(conn, _usuario(conn, 1), periodo, [materia])
    antes = conn.execute(
        "SELECT pe.updated_at::text, pm.agregada::text FROM plan_estudiante pe "
        "JOIN plan_materia pm ON pm.plan_id = pe.id WHERE pe.id = %s",
        (plan,),
    ).fetchone()

    _migrar(monkeypatch)
    _migrar(monkeypatch)  # idempotente
    assert _columnas(conn) == esperado
    assert conn.execute("SELECT to_regclass('public.preferencias_planificacion')").fetchone()[0]
    # El plan sigue ahí, con sus preferencias vacías y las mismas fechas.
    despues = conn.execute(
        "SELECT pe.jornadas, pe.dias_libres, pe.motivos, pe.preferencias_actualizadas, "
        "(pe.updated_at AT TIME ZONE current_setting('TimeZone'))::text, "
        "(pm.agregada AT TIME ZONE current_setting('TimeZone'))::text, pm.materia_id "
        "FROM plan_estudiante pe JOIN plan_materia pm ON pm.plan_id = pe.id WHERE pe.id = %s",
        (plan,),
    ).fetchone()
    assert despues == ([], [], [], None, antes[0], antes[1], materia)


def test_reglas_de_unicidad(conn):
    periodo = _periodo(conn)
    a = _materia(conn, periodo, "CBAS-M03A")
    b = _materia(conn, periodo, "CBAS-M01B")
    with pytest.raises(psycopg.errors.UniqueViolation):
        _materia(conn, periodo, "CBAS-M03A")
    # Un par de equivalentes se guarda una sola vez, con el id menor primero.
    menor, mayor = sorted([a, b])
    conn.execute(
        "INSERT INTO equivalencia_materia (periodo_id, materia_a_id, materia_b_id) VALUES (%s, %s, %s)",
        (periodo, menor, mayor),
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "INSERT INTO equivalencia_materia (periodo_id, materia_a_id, materia_b_id) VALUES (%s, %s, %s)",
            (periodo, mayor, menor),
        )
    usuario = _usuario(conn, 1)
    plan = _plan(conn, usuario, periodo, [a])
    with pytest.raises(psycopg.errors.UniqueViolation):
        _plan(conn, usuario, periodo, [b])
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(
            "INSERT INTO plan_materia (plan_id, materia_id, posicion) VALUES (%s, %s, 1)",
            (plan, a),
        )


def test_borrar_la_cuenta_borra_sus_planes(conn):
    periodo = _periodo(conn)
    a = _materia(conn, periodo, "CBAS-M03A")
    usuario = _usuario(conn, 1)
    _plan(conn, usuario, periodo, [a])
    conn.execute("DELETE FROM usuario WHERE id = %s", (usuario,))
    assert conn.execute("SELECT COUNT(*) FROM plan_estudiante").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM plan_materia").fetchone()[0] == 0


def test_la_demanda_no_muestra_menos_de_10_estudiantes(conn):
    periodo = _periodo(conn)
    a = _materia(conn, periodo, "CBAS-M03A")
    b = _materia(conn, periodo, "CBAS-M01B")
    for n in range(10):
        materias = [a, b] if n < 9 else [a]
        _plan(conn, _usuario(conn, n), periodo, materias)
    filas = conn.execute(
        "SELECT periodo, codigo, estudiantes FROM demanda_planificacion ORDER BY codigo"
    ).fetchall()
    assert filas == [("202710", "CBAS-M03A", 10)]


def test_las_preferencias_no_muestran_menos_de_10_estudiantes(conn):
    periodo = _periodo(conn)
    for n in range(10):
        plan = _plan(conn, _usuario(conn, n), periodo, [])
        # Los 10 prefieren la noche y tienen libre el sábado; 9 trabajan; uno
        # solo prefiere la mañana.
        conn.execute(
            """
            UPDATE plan_estudiante
            SET jornadas = %s::jsonb, dias_libres = %s::jsonb, motivos = %s::jsonb,
                preferencias_actualizadas = NOW()
            WHERE id = %s
            """,
            (
                '["morning", "night"]' if n == 0 else '["night"]',
                '["Sábado"]',
                '["work"]' if n < 9 else '["internship"]',
                plan,
            ),
        )
    filas = conn.execute(
        "SELECT periodo, pregunta, valor, estudiantes FROM preferencias_planificacion ORDER BY pregunta, valor"
    ).fetchall()
    assert filas == [("202710", "dia_libre", "Sábado", 10), ("202710", "jornada", "night", 10)]


def _opcion(c, plan, opcion_id="a", posicion=0, preferida=False, por_que=None):
    return c.execute(
        "INSERT INTO opcion_horario (plan_id, opcion_id, posicion, preferida, por_que) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (plan, opcion_id, posicion, preferida, por_que),
    ).fetchone()[0]


def _clase(c, opcion, materia, dia=1, inicio=7, horas=2, tipo="theory"):
    c.execute(
        "INSERT INTO opcion_clase (opcion, materia_id, tipo, dia, hora_inicio, horas) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (opcion, materia, tipo, dia, inicio, horas),
    )


def _plan_con_materia(c):
    periodo = _periodo(c)
    materia = _materia(c, periodo, "CBAS-M03A")
    plan = _plan(c, _usuario(c, 1), periodo, [materia])
    return plan, materia


def test_la_migracion_crea_las_tablas_de_horarios_y_se_repite(conn, monkeypatch):
    esperado = [f for f in _columnas(conn) if f[0] in TABLAS_OPCIONES]
    assert esperado
    for tabla in TABLAS_OPCIONES:
        conn.execute(f"DROP TABLE {tabla}")
    assert [f for f in _columnas(conn) if f[0] in TABLAS_OPCIONES] == []

    _migrar(monkeypatch)
    _migrar(monkeypatch)  # idempotente
    assert [f for f in _columnas(conn) if f[0] in TABLAS_OPCIONES] == esperado
    # Las mismas reglas que en init.sql: un solo preferido por plan.
    plan, _ = _plan_con_materia(conn)
    _opcion(conn, plan, "a", 0, preferida=True)
    with pytest.raises(psycopg.errors.UniqueViolation):
        _opcion(conn, plan, "b", 1, preferida=True)


def test_reglas_de_los_horarios(conn):
    plan, materia = _plan_con_materia(conn)
    opcion = _opcion(conn, plan, "a", 0, preferida=True, por_que="Trabajo")
    # El id de la app y la posición no se repiten en un plan; el preferido es uno.
    with pytest.raises(psycopg.errors.UniqueViolation):
        _opcion(conn, plan, "a", 1)
    with pytest.raises(psycopg.errors.UniqueViolation):
        _opcion(conn, plan, "b", 0)
    with pytest.raises(psycopg.errors.UniqueViolation):
        _opcion(conn, plan, "b", 1, preferida=True)
    _opcion(conn, plan, "b", 1)
    with pytest.raises(psycopg.errors.CheckViolation):
        _opcion(conn, plan, "c", 5)  # hasta 5: posiciones 0 a 4
    with pytest.raises(psycopg.errors.StringDataRightTruncation):
        _opcion(conn, plan, "d", 2, por_que="x" * 301)

    conn.execute("INSERT INTO opcion_materia (opcion, materia_id, posicion) VALUES (%s, %s, 0)", (opcion, materia))
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute("INSERT INTO opcion_materia (opcion, materia_id, posicion) VALUES (%s, %s, 1)", (opcion, materia))

    _clase(conn, opcion, materia, dia=6, inicio=19, horas=2)  # termina a las 21
    with pytest.raises(psycopg.errors.UniqueViolation):
        _clase(conn, opcion, materia, dia=6, inicio=19, horas=1)
    for malas in (
        {"dia": 0}, {"dia": 7}, {"inicio": 6}, {"inicio": 21}, {"horas": 0},
        {"inicio": 20, "horas": 2}, {"tipo": "other"},
    ):
        with pytest.raises(psycopg.errors.CheckViolation):
            _clase(conn, opcion, materia, **{"dia": 2, **malas})


def test_borrar_el_plan_o_la_cuenta_borra_sus_horarios(conn):
    plan, materia = _plan_con_materia(conn)
    opcion = _opcion(conn, plan, "a", 0, preferida=True)
    conn.execute("INSERT INTO opcion_materia (opcion, materia_id, posicion) VALUES (%s, %s, 0)", (opcion, materia))
    _clase(conn, opcion, materia)
    conn.execute("DELETE FROM usuario")
    for tabla in ["plan_estudiante"] + TABLAS_OPCIONES:
        assert conn.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0] == 0, tabla


def test_el_porque_no_sale_en_ninguna_vista(conn):
    vistas = conn.execute(
        "SELECT viewname, definition FROM pg_views WHERE schemaname = 'public'"
    ).fetchall()
    assert vistas  # las de demanda y preferencias
    for nombre, definicion in vistas:
        assert "por_que" not in definicion and "opcion_horario" not in definicion, nombre


def test_el_script_para_el_dba_crea_lo_mismo(conn):
    esperado = [f for f in _columnas(conn) if f[0] in TABLAS_OPCIONES]
    for tabla in TABLAS_OPCIONES:
        conn.execute(f"DROP TABLE {tabla}")
    script = (RAIZ / "docs" / "sql" / "planificacion_opciones.sql").read_text(encoding="utf-8")
    conn.execute(script)
    conn.execute(script)  # idempotente
    assert [f for f in _columnas(conn) if f[0] in TABLAS_OPCIONES] == esperado
