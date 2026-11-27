"""
Forma de los horarios («opciones») de `PUT /api/planning/{term}/options`, sin
base de datos: lo que se revisa antes de guardar (`_validar_opciones`).

400 con lo mal formado o repetido; 422 con lo que rompe una regla del horario
(un solo preferido, porqué de hasta 300 caracteres, clases de lunes a sábado de
7:00 a 21:00, código de la clase dentro de las materias del horario, clases que
no se montan). Lo que depende de la lista de materias (códigos, equivalentes,
créditos) se prueba con base en test_planning_options_routes.py.
"""
import os
import sys

import pytest

from conftest import RAIZ

sys.path.insert(0, str(RAIZ / "backend"))
# auth/routes.py lee el tenant al importarse.
os.environ.setdefault("AZURE_TENANT_ID", "tenant-utb")

pytest.importorskip("fastapi")
from fastapi import HTTPException  # noqa: E402

from app.routes import planning_routes as rutas  # noqa: E402


def _bloque(**cambios):
    return {"code": "CBAS-M03A", "kind": "theory", "day": 1, "start": 7, "hours": 2, **cambios}


def _opcion(id="a", **cambios):
    return {"id": id, "subjects": ["CBAS-M03A", "CHUL-I03A"], "preferred": True, "blocks": [_bloque()], **cambios}


def _validar(*opciones):
    return rutas._validar_opciones(rutas.OptionsRequest(options=list(opciones)))


def _rechaza(codigo, texto, *opciones):
    with pytest.raises(HTTPException) as e:
        _validar(*opciones)
    assert e.value.status_code == codigo
    assert texto in e.value.detail


def test_un_horario_valido_sale_limpio():
    [o] = _validar(_opcion(id=" a ", why="  Trabajo en la tarde  "))
    assert o == {
        "id": "a",
        "subjects": ["CBAS-M03A", "CHUL-I03A"],
        "preferred": True,
        "why": "Trabajo en la tarde",
        "blocks": [{"code": "CBAS-M03A", "kind": "theory", "day": 1, "start": 7, "hours": 2}],
    }
    assert _validar(_opcion(why="   "))[0]["why"] is None
    assert _validar(_opcion())[0]["why"] is None


def test_sin_horarios_es_valido_y_no_pide_preferido():
    assert _validar() == []


def test_hasta_cinco_horarios():
    cinco = [_opcion(id=str(n), preferred=n == 0) for n in range(5)]
    assert len(_validar(*cinco)) == 5
    _rechaza(400, "como máximo 5", *cinco, _opcion(id="6", preferred=False))


def test_los_ids():
    _rechaza(400, "repetido", _opcion(id="a"), _opcion(id="a", preferred=False))
    _rechaza(400, "id de un horario", _opcion(id="  "))
    _rechaza(400, "id de un horario", _opcion(id="x" * 65))
    assert _validar(_opcion(id="x" * 64))


def test_las_materias():
    _rechaza(400, "código vacío", _opcion(subjects=["CBAS-M03A", " "]))
    _rechaza(400, "CBAS-M03A está repetida", _opcion(subjects=["CBAS-M03A", "CBAS-M03A"]))
    _rechaza(400, "como máximo 30", _opcion(subjects=[f"M{n}" for n in range(31)], blocks=[]))


def test_un_solo_preferido():
    _rechaza(422, "preferido", _opcion(id="a"), _opcion(id="b"))
    _rechaza(422, "preferido", _opcion(id="a", preferred=False), _opcion(id="b", preferred=False))
    assert _validar(_opcion(id="a"), _opcion(id="b", preferred=False))


def test_el_porque_llega_a_300_caracteres():
    assert _validar(_opcion(why="x" * 300))
    _rechaza(422, "300", _opcion(why="x" * 301))


def test_las_clases_van_de_lunes_a_sabado_de_7_a_21():
    assert _validar(_opcion(blocks=[_bloque(day=6, start=19, hours=2)]))  # termina a las 21
    assert _validar(_opcion(blocks=[_bloque(start=20, hours=1)]))
    _rechaza(422, "lunes a sábado", _opcion(blocks=[_bloque(day=0)]))
    _rechaza(422, "lunes a sábado", _opcion(blocks=[_bloque(day=7)]))
    _rechaza(422, "7:00 a 21:00", _opcion(blocks=[_bloque(start=6)]))
    _rechaza(422, "7:00 a 21:00", _opcion(blocks=[_bloque(start=20, hours=2)]))
    _rechaza(422, "7:00 a 21:00", _opcion(blocks=[_bloque(hours=0)]))
    _rechaza(422, "7:00 a 21:00", _opcion(blocks=[_bloque(start=21, hours=1)]))


def test_el_tipo_de_clase():
    assert _validar(_opcion(blocks=[_bloque(kind="lab")]))
    _rechaza(422, "practice", _opcion(blocks=[_bloque(kind="practice")]))


def test_la_clase_es_de_una_materia_del_horario():
    _rechaza(422, "IIND-P09A no es de una materia del horario a", _opcion(blocks=[_bloque(code="IIND-P09A")]))


def test_las_clases_no_se_montan_en_un_horario():
    montadas = [_bloque(start=8, hours=2), _bloque(code="CHUL-I03A", start=9, hours=2)]
    _rechaza(422, "se montan", _opcion(blocks=montadas))
    _rechaza(422, "se montan", _opcion(blocks=[_bloque(start=8, hours=3), _bloque(start=9, hours=1, kind="lab")]))
    # Una pegada a la otra, o el mismo rato otro día, no se montan.
    pegadas = [_bloque(start=8, hours=2), _bloque(code="CHUL-I03A", start=10, hours=2)]
    assert _validar(_opcion(blocks=pegadas))
    assert _validar(_opcion(blocks=[_bloque(), _bloque(code="CHUL-I03A", day=2)]))
    # En otro horario sí pueden coincidir.
    assert _validar(_opcion(id="a"), _opcion(id="b", preferred=False))


def test_los_campos_mal_tipados_no_pasan_el_modelo():
    with pytest.raises(Exception):
        rutas.OptionsRequest(options=[{"id": "a", "subjects": "CBAS-M03A"}])
    with pytest.raises(Exception):
        rutas.OptionsRequest(options=[_opcion(blocks=[_bloque(day="lunes")])])
