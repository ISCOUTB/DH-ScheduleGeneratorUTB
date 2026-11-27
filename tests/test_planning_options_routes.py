"""
Rutas de los horarios («opciones») de la planificación
(`/api/planning/{term}/options`), con la base de prueba (`DH_TEST_DATABASE_URL`):

- piden sesión (401 sin ella); los horarios son de quien tiene la sesión, nunca
  de un id que venga en el cuerpo ni en la consulta;
- `GET`: 404 sin horarios (o con período inexistente o borrador); con ellos,
  `{term, editable, updatedAt, options}` en el orden guardado, con `why` solo si
  se respondió y las clases por día y hora;
- `PUT`: reemplaza todos los horarios (con la lista vacía los borra) y devuelve
  lo mismo que el `GET`; repetirlo no cambia el resultado;
- rechazos: período cerrado o fuera de su ventana (409, también si se cierra en
  el medio), formas inválidas (400/422), materias que no están en la lista
  (422), dos códigos de la misma materia en un horario (422) y más de 20
  créditos por horario (422); un guardado rechazado no deja nada a medias;
- crear los horarios no cambia las materias del plan.
"""
import os
import sys
from datetime import datetime, timedelta, timezone

from conftest import RAIZ

sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "backend" / "scripts"))
# auth/routes.py lee el tenant al importarse.
os.environ.setdefault("AZURE_TENANT_ID", "tenant-utb")

from app import main  # noqa: E402
from app.auth import routes as auth_routes  # noqa: E402
from app.db import repository  # noqa: E402

# La fixture `api` (cliente, base y dos usuarios) está en conftest.py.

URL = "/api/planning/202710/options"


def _bloque(codigo="CBAS-M03A", **cambios):
    return {"code": codigo, "kind": "theory", "day": 1, "start": 7, "hours": 2, **cambios}


def _opcion(id="a", **cambios):
    return {"id": id, "subjects": ["CBAS-M03A", "CHUL-I03A"], "preferred": True, "blocks": [_bloque()], **cambios}


def _guardado(bd, usuario_id):
    """Lo que hay guardado del estudiante, sin pasar por la API."""
    return (
        bd.execute(
            "SELECT oh.opcion_id, oh.posicion, oh.preferida, oh.por_que FROM opcion_horario oh "
            "JOIN plan_estudiante pe ON pe.id = oh.plan_id WHERE pe.usuario_id = %s ORDER BY oh.posicion",
            (usuario_id,),
        ).fetchall(),
        bd.execute("SELECT COUNT(*) FROM opcion_materia").fetchone()[0],
        bd.execute("SELECT COUNT(*) FROM opcion_clase").fetchone()[0],
    )


def test_los_horarios_piden_sesion(api):
    client, _, _, _ = api
    main.app.dependency_overrides.pop(auth_routes.require_user, None)
    assert client.get(URL).status_code == 401
    assert client.put(URL, json={"options": []}).status_code == 401


def test_sin_horarios_el_get_da_404(api):
    client, _, _, _ = api
    assert client.get(URL).status_code == 404
    assert client.get("/api/planning/202620/options").status_code == 404


def test_guardar_y_leer_los_horarios_en_orden(api):
    client, bd, _, ids = api
    envio = {
        "options": [
            _opcion(
                id="a",
                preferred=False,
                why="Trabajo por las tardes",
                blocks=[_bloque(day=3, start=9), _bloque(start=10, hours=3, kind="lab", code="CHUL-I03A")],
            ),
            _opcion(id="b", subjects=["CBAS-M01B"], blocks=[_bloque("CBAS-M01B", day=6, start=19, hours=2)]),
        ]
    }
    r = client.put(URL, json=envio)
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["term"] == "202710" and cuerpo["editable"] is True
    assert datetime.fromisoformat(cuerpo["updatedAt"]).utcoffset() is not None
    assert cuerpo["options"] == [
        {
            "id": "a",
            "subjects": ["CBAS-M03A", "CHUL-I03A"],
            "preferred": False,
            "why": "Trabajo por las tardes",
            # Las clases salen por día y hora.
            "blocks": [_bloque(start=10, hours=3, kind="lab", code="CHUL-I03A"), _bloque(day=3, start=9)],
        },
        {  # sin `why`: no se contestó, no sale
            "id": "b",
            "subjects": ["CBAS-M01B"],
            "preferred": True,
            "blocks": [_bloque("CBAS-M01B", day=6, start=19, hours=2)],
        },
    ]
    leido = client.get(URL)
    assert leido.status_code == 200
    assert leido.json() == cuerpo
    assert _guardado(bd, ids[0])[0] == [("a", 0, False, "Trabajo por las tardes"), ("b", 1, True, None)]


def test_el_put_reemplaza_todo_y_se_puede_repetir(api):
    client, bd, _, ids = api
    primero = {"options": [_opcion(id="a"), _opcion(id="b", preferred=False)]}
    assert client.put(URL, json=primero).status_code == 200
    assert client.put(URL, json=primero).json() == client.get(URL).json()
    assert [o["id"] for o in client.put(URL, json={"options": [_opcion(id="c")]}).json()["options"]] == ["c"]
    assert _guardado(bd, ids[0]) == ([("c", 0, True, None)], 2, 1)
    # Vacío los borra (el plan queda).
    assert client.put(URL, json={"options": []}).json()["options"] == []
    assert client.get(URL).status_code == 404
    assert _guardado(bd, ids[0]) == ([], 0, 0)
    assert bd.execute("SELECT COUNT(*) FROM plan_estudiante").fetchone()[0] == 1


def test_cada_estudiante_ve_solo_sus_horarios(api):
    client, _, entrar_como, ids = api
    # Un id en el cuerpo o en la consulta no cambia de quién son los horarios.
    client.put(URL, json={"options": [_opcion(id="a")], "usuario_id": ids[1], "db_user_id": ids[1]})
    assert client.get(f"{URL}?usuario_id={ids[1]}").status_code == 200
    entrar_como(2)
    assert client.get(URL).status_code == 404
    client.put(URL, json={"options": [_opcion(id="z", subjects=["RULE-I03B"], blocks=[])]})
    assert [o["id"] for o in client.get(URL).json()["options"]] == ["z"]
    entrar_como(1)
    assert [o["id"] for o in client.get(URL).json()["options"]] == ["a"]


def test_las_reglas_del_horario_se_rechazan(api):
    client, bd, _, ids = api
    put = lambda *opciones: client.put(URL, json={"options": list(opciones)})  # noqa: E731
    assert put(*[_opcion(id=str(n), preferred=n == 0) for n in range(6)]).status_code == 400
    assert put(_opcion(id="a"), _opcion(id="a", preferred=False)).status_code == 400
    assert put(_opcion(id="a"), _opcion(id="b")).status_code == 422  # dos preferidos
    assert put(_opcion(preferred=False)).status_code == 422  # ninguno
    assert put(_opcion(why="x" * 301)).status_code == 422
    assert put(_opcion(blocks=[_bloque(start=20, hours=2)])).status_code == 422
    assert put(_opcion(blocks=[_bloque(day=7)])).status_code == 422
    assert put(_opcion(blocks=[_bloque("IIND-P09A")])).status_code == 422  # no es de las materias del horario
    assert put(_opcion(blocks=[_bloque(start=8, hours=2), _bloque("CHUL-I03A", start=9)])).status_code == 422
    assert client.put(URL, json={"options": "a"}).status_code == 422
    assert client.put(URL, json={}).status_code == 422
    assert _guardado(bd, ids[0]) == ([], 0, 0)


def test_las_materias_se_revisan_contra_la_lista(api):
    client, bd, _, _ = api

    def put(*materias):
        return client.put(URL, json={"options": [_opcion(subjects=list(materias), blocks=[])]})

    r = put("CBAS-M03A", "NO-EXISTE")
    assert r.status_code == 422
    assert r.json()["detail"] == "Estas materias no están en la lista de 2027-1: NO-EXISTE."

    r = put("CHUL-I03A", "CBAS-M01B", "RULE-I03B")  # el código viejo y el nuevo de Inglés III
    assert r.status_code == 422
    assert r.json()["detail"] == "CHUL-I03A y RULE-I03B son la misma materia: deja solo una en el horario a."
    # En horarios distintos sí.
    en_dos = {
        "options": [
            _opcion(id="a", subjects=["CHUL-I03A"], blocks=[]),
            _opcion(id="b", subjects=["RULE-I03B"], blocks=[], preferred=False),
        ]
    }
    assert client.put(URL, json=en_dos).status_code == 200

    r = put("IIND-P09A", "CBAS-M03A", "CBAS-M01B")  # 15 + 4 + 3 = 22
    assert r.status_code == 422
    assert r.json()["detail"] == "El horario a pasa del tope de 20 créditos (22)."
    assert put("IIND-P09A", "CBAS-M01B", "CHUL-I03A").status_code == 200  # 20, justo
    assert put("CBAS-F03A").status_code == 200  # sin créditos cuenta 0
    # Cada horario cuenta sus créditos: dos de 15 no suman 30.
    dos_grandes = {
        "options": [
            _opcion(id="a", subjects=["IIND-P09A"], blocks=[]),
            _opcion(id="b", subjects=["IIND-P09A"], blocks=[], preferred=False),
        ]
    }
    assert client.put(URL, json=dos_grandes).status_code == 200

    # Una materia que salió de la lista se conserva si ya estaba en los horarios.
    assert put("CBAS-M01B").status_code == 200
    bd.execute("UPDATE materia_planificable SET activa = FALSE WHERE codigo IN ('CBAS-M01B', 'CBAS-M03A')")
    assert put("CBAS-M01B", "CHUL-I03A").status_code == 200
    r = put("CBAS-M03A")
    assert r.status_code == 422 and "CBAS-M03A" in r.json()["detail"]


def test_un_guardado_rechazado_no_deja_nada_a_medias(api):
    client, bd, _, ids = api
    r = client.put(
        URL,
        json={"options": [_opcion(id="a"), _opcion(id="b", subjects=["NO-EXISTE"], blocks=[], preferred=False)]},
    )
    assert r.status_code == 422
    # Ni el plan vacío queda creado.
    assert bd.execute("SELECT COUNT(*) FROM plan_estudiante").fetchone()[0] == 0

    assert client.put(URL, json={"options": [_opcion(id="a")]}).status_code == 200
    antes = _guardado(bd, ids[0])
    pasado = _opcion(id="m", subjects=["IIND-P09A", "CBAS-M03A", "CBAS-M01B"], blocks=[], preferred=False)
    r = client.put(URL, json={"options": [_opcion(id="n"), pasado]})
    assert r.status_code == 422
    assert _guardado(bd, ids[0]) == antes


def test_el_periodo_se_revisa_y_se_revisa_otra_vez_al_guardar(api, monkeypatch):
    client, bd, _, ids = api
    client.put(URL, json={"options": [_opcion(id="a")]})
    antes = _guardado(bd, ids[0])
    ahora = datetime.now(timezone.utc)
    for columna, fecha in [("abre", ahora + timedelta(days=1)), ("cierra", ahora - timedelta(days=1))]:
        bd.execute("UPDATE periodo_planificacion SET abre = NULL, cierra = NULL")
        bd.execute(f"UPDATE periodo_planificacion SET {columna} = %s", (fecha,))
        r = client.put(URL, json={"options": [_opcion(id="b")]})
        assert r.status_code == 409, columna
        assert r.json()["detail"] == "La planificación de 2027-1 no está abierta."
        assert _guardado(bd, ids[0]) == antes
    # Cerrado se puede leer, con `editable` en falso, pero no cambiar.
    bd.execute("UPDATE periodo_planificacion SET abre = NULL, cierra = NULL, estado = 'cerrado'")
    assert client.get(URL).json()["editable"] is False
    assert client.put(URL, json={"options": []}).status_code == 409
    assert _guardado(bd, ids[0]) == antes

    # El período se cierra entre la primera lectura y el guardado.
    bd.execute("UPDATE periodo_planificacion SET estado = 'abierto'")
    leer = repository.get_planning_term

    def leido_antes_de_cerrar(term):
        periodo = leer(term)
        bd.execute("UPDATE periodo_planificacion SET estado = 'cerrado'")
        return periodo

    monkeypatch.setattr(repository, "get_planning_term", leido_antes_de_cerrar)
    r = client.put(URL, json={"options": [_opcion(id="b")]})
    assert r.status_code == 409
    assert _guardado(bd, ids[0]) == antes
    monkeypatch.undo()

    bd.execute("UPDATE periodo_planificacion SET estado = 'borrador'")
    assert client.get(URL).status_code == 404


def test_los_horarios_no_cambian_el_plan_de_materias(api):
    client, bd, _, ids = api
    client.put("/api/planning/202710/plan", json={"codes": ["CBAS-M01B"]})
    plan = client.get("/api/planning/202710/plan").json()
    assert client.put(URL, json={"options": [_opcion(id="a")]}).status_code == 200
    assert client.get("/api/planning/202710/plan").json() == plan
    # Borrar la cuenta borra sus horarios.
    bd.execute("DELETE FROM usuario WHERE id = %s", (ids[0],))
    assert _guardado(bd, ids[0]) == ([], 0, 0)
