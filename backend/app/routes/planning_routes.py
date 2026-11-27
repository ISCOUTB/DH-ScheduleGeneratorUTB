# routes/planning_routes.py
"""
Planificación del período siguiente (HU #380 de la app móvil).

El estudiante arma la lista de materias que piensa ver el próximo período, así
se sabe de antemano qué materias se quieren ver (la vista `demanda_planificacion`
da los conteos, solo de 10 estudiantes o más). No hay sugerencias: las agrega a
mano desde la lista del período (`materia_planificable`, que se carga con
scripts/cargar_lista_planificacion.py), que trae también las materias que no se
dictan este período.

El período y la lista son públicos (salen de la oferta y de las mallas). El plan
y las preferencias de horario son de quien tiene la sesión (cookie de la web o
Bearer de la app), nunca de un id que venga en el cuerpo.
"""
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from ..auth.routes import require_user
from ..db import repository

router = APIRouter(prefix="/api/planning", tags=["planning"])

# El mismo tope de créditos del generador (`max_credits` por defecto) y de la app.
MAX_PLAN_CREDITS = 20
# Tope defensivo de materias por plan.
MAX_PLAN_SUBJECTS = 30

# Preferencias de horario: las opciones de cada pregunta, en su orden canónico
# (los mismos valores de la app). La opción exclusiva va sola en su pregunta.
JORNADAS = ("morning", "afternoon", "night", "noPreference")
DIAS_LIBRES = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado")
MOTIVOS = ("work", "internship", "other", "preferNotToSay")
# (campo del JSON, columna de plan_estudiante, opciones, opción exclusiva)
_PREGUNTAS = (
    ("dayParts", "jornadas", JORNADAS, "noPreference"),
    ("preferredFreeDays", "dias_libres", DIAS_LIBRES, None),
    ("reasons", "motivos", MOTIVOS, "preferNotToSay"),
)


class PlanRequest(BaseModel):
    codes: List[str]


class PreferencesRequest(BaseModel):
    """Las tres respuestas; una que no viene (o viene null) queda vacía."""

    dayParts: Optional[List[str]] = None
    preferredFreeDays: Optional[List[str]] = None
    reasons: Optional[List[str]] = None


def _iso(fecha: datetime | None) -> str | None:
    return fecha.isoformat() if fecha else None


def _creditos(valor: Decimal | None) -> float | None:
    return float(valor) if valor is not None else None


def _numero(valor: Decimal) -> str:
    return str(int(valor)) if valor == int(valor) else str(valor.normalize())


def _user_id(user: dict) -> int:
    uid = user.get("db_user_id")
    if not uid:
        raise HTTPException(status_code=400, detail="Usuario no vinculado a la base de datos")
    return uid


async def _periodo(term: str) -> Dict[str, Any]:
    """El período `term`; 404 si no existe o es un borrador."""
    periodo = await run_in_threadpool(repository.get_planning_term, term)
    if not periodo or periodo["estado"] == "borrador":
        raise HTTPException(status_code=404, detail="Período de planificación no encontrado.")
    return periodo


def _no_editable(periodo: Dict[str, Any]) -> HTTPException:
    return HTTPException(
        status_code=409,
        detail=f"La planificación de {periodo['etiqueta']} no está abierta.",
    )


def _plan(periodo: Dict[str, Any], plan: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "term": periodo["periodo"],
        "editable": bool(periodo["editable"]),
        "updatedAt": _iso(plan["updated_at"]),
        "subjects": [
            {
                "code": m["codigo"],
                "name": m["nombre"],
                "credits": _creditos(m["creditos"]),
                "active": m["activa"],
            }
            for m in plan["subjects"]
        ],
    }


def _preferencias(periodo: Dict[str, Any], guardadas: Dict[str, Any]) -> Dict[str, Any]:
    respuesta: Dict[str, Any] = {
        "term": periodo["periodo"],
        "editable": bool(periodo["editable"]),
        "updatedAt": _iso(guardadas["preferencias_actualizadas"]),
    }
    for campo, columna, opciones, _ in _PREGUNTAS:
        elegidas = guardadas[columna] or []
        respuesta[campo] = [o for o in opciones if o in elegidas]
    return respuesta


def _respuestas(body: PreferencesRequest) -> Dict[str, List[str]]:
    """Las tres respuestas de `body` por columna, en el orden canónico.

    400 con una opción repetida; 422 con una opción que no existe (la nombra) o
    con la opción exclusiva junto a otra de su pregunta."""
    dadas = {campo: getattr(body, campo) or [] for campo, _, _, _ in _PREGUNTAS}
    for campo, valores in dadas.items():
        vistos: set[str] = set()
        for valor in valores:
            if valor in vistos:
                raise HTTPException(status_code=400, detail=f"La opción {valor} está repetida en {campo}.")
            vistos.add(valor)
    for campo, _, opciones, _ in _PREGUNTAS:
        desconocidas = [v for v in dadas[campo] if v not in opciones]
        if desconocidas:
            raise HTTPException(
                status_code=422,
                detail=f"Estas opciones no existen en {campo}: {', '.join(desconocidas)}.",
            )
    for campo, _, _, exclusiva in _PREGUNTAS:
        if exclusiva in dadas[campo] and len(dadas[campo]) > 1:
            raise HTTPException(
                status_code=422,
                detail=f"{exclusiva} va sola: no se puede elegir junto a otras opciones en {campo}.",
            )
    return {columna: [o for o in opciones if o in dadas[campo]] for campo, columna, opciones, _ in _PREGUNTAS}


@router.get("/current")
async def current_term():
    """El período que se está planificando: abierto y dentro de su ventana."""
    periodo = await run_in_threadpool(repository.get_planning_term_current)
    if not periodo:
        raise HTTPException(status_code=404, detail="No hay un período en planificación.")
    return {
        "term": periodo["periodo"],
        "label": periodo["etiqueta"],
        "listVersion": periodo["version_lista"],
        "opensAt": _iso(periodo["abre"]),
        "closesAt": _iso(periodo["cierra"]),
    }


@router.get("/{term}/subjects")
async def term_subjects(term: str):
    """La lista de materias del período (las activas), por nombre."""
    periodo = await _periodo(term)
    materias = await run_in_threadpool(repository.get_planning_subjects, periodo["id"])
    return {
        "term": periodo["periodo"],
        "listVersion": periodo["version_lista"],
        "subjects": [
            {
                "code": m["codigo"],
                "name": m["nombre"],
                "credits": _creditos(m["creditos"]),
                "area": m["area"],
                "levels": m["niveles"],
                "programs": m["programas"],
                "nameTruncated": m["nombre_cortado"],
                "equivalentCodes": list(m["equivalentes"]),
            }
            for m in materias
        ],
    }


@router.get("/{term}/plan")
async def get_plan(term: str, user: dict = Depends(require_user)):
    """El plan de quien tiene la sesión (vacío si no tiene)."""
    uid = _user_id(user)
    periodo = await _periodo(term)
    plan = await run_in_threadpool(repository.get_student_plan, uid, periodo["id"])
    return _plan(periodo, plan)


@router.put("/{term}/plan")
async def put_plan(term: str, body: PlanRequest, user: dict = Depends(require_user)):
    """Reemplaza el plan de quien tiene la sesión por `codes`, en ese orden.

    Revisa lo mismo que la app: el período abierto, sin materias repetidas
    (tampoco dos códigos de la misma materia), solo materias de la lista y
    hasta 20 créditos. Una materia que salió de la
    lista se conserva si ya estaba en el plan. Repetirlo no cambia el resultado.
    """
    uid = _user_id(user)
    periodo = await _periodo(term)
    if not periodo["editable"]:
        raise _no_editable(periodo)

    codigos = [c.strip() for c in body.codes]
    if any(not c for c in codigos):
        raise HTTPException(status_code=400, detail="Hay un código de materia vacío.")
    if len(codigos) > MAX_PLAN_SUBJECTS:
        raise HTTPException(
            status_code=400,
            detail=f"Un plan tiene como máximo {MAX_PLAN_SUBJECTS} materias.",
        )
    vistos: set[str] = set()
    for codigo in codigos:
        if codigo in vistos:
            raise HTTPException(status_code=400, detail=f"La materia {codigo} está repetida.")
        vistos.add(codigo)

    # El período, las materias de la lista y los créditos se revisan dentro de
    # la transacción del guardado, con la fila del plan bloqueada.
    try:
        await run_in_threadpool(
            repository.replace_student_plan, uid, periodo["id"], codigos, MAX_PLAN_CREDITS
        )
    except repository.PlanningTermNotEditable:
        raise _no_editable(periodo)
    except repository.PlanSubjectsNotInList as e:
        raise HTTPException(
            status_code=422,
            detail=f"Estas materias no están en la lista de {periodo['etiqueta']}: {', '.join(e.codigos)}.",
        )
    except repository.PlanEquivalentSubjects as e:
        raise HTTPException(
            status_code=422,
            detail=f"{e.codigo_a} y {e.codigo_b} son la misma materia: deja solo una.",
        )
    except repository.PlanOverCreditLimit as e:
        raise HTTPException(
            status_code=422,
            detail=f"El plan pasa del tope de {MAX_PLAN_CREDITS} créditos ({_numero(e.total)}).",
        )
    plan = await run_in_threadpool(repository.get_student_plan, uid, periodo["id"])
    return _plan(periodo, plan)


@router.get("/{term}/preferences")
async def get_preferences(term: str, user: dict = Depends(require_user)):
    """Las preferencias de horario de quien tiene la sesión (vacías si no respondió)."""
    uid = _user_id(user)
    periodo = await _periodo(term)
    guardadas = await run_in_threadpool(repository.get_plan_preferences, uid, periodo["id"])
    return _preferencias(periodo, guardadas)


@router.put("/{term}/preferences")
async def put_preferences(term: str, body: PreferencesRequest, user: dict = Depends(require_user)):
    """Reemplaza las tres respuestas de quien tiene la sesión (jornadas, días
    libres y motivos) y las devuelve como el GET. Sin plan, lo crea vacío.

    El período se revisa otra vez dentro de la transacción del guardado: si se
    cerró en el medio, 409 y no se guarda nada."""
    uid = _user_id(user)
    periodo = await _periodo(term)
    if not periodo["editable"]:
        raise _no_editable(periodo)
    respuestas = _respuestas(body)
    try:
        guardadas = await run_in_threadpool(
            repository.save_plan_preferences,
            uid,
            periodo["id"],
            respuestas["jornadas"],
            respuestas["dias_libres"],
            respuestas["motivos"],
        )
    except repository.PlanningTermNotEditable:
        raise _no_editable(periodo)
    return _preferencias(periodo, guardadas)


# --- Horarios («opciones») ------------------------------------------------------

# Reglas de la app: hasta 5 horarios, clases de lunes (1) a sábado (6), de 7:00
# a 21:00, y el mismo tope de créditos del plan por horario.
MAX_OPTIONS = 5
MAX_WHY = 300
MAX_OPTION_ID = 64
BLOCK_KINDS = ("theory", "lab")
FIRST_DAY, LAST_DAY = 1, 6
FIRST_HOUR, END_HOUR = 7, 21


class OptionBlockRequest(BaseModel):
    code: str
    kind: str
    day: int
    start: int
    hours: int


class OptionRequest(BaseModel):
    id: str
    subjects: List[str]
    preferred: bool = False
    why: Optional[str] = None
    blocks: List[OptionBlockRequest] = []


class OptionsRequest(BaseModel):
    options: List[OptionRequest]


def _opciones_respuesta(
    periodo: Dict[str, Any], guardadas: Dict[str, Any]
) -> Dict[str, Any]:
    opciones = []
    for o in guardadas["options"]:
        opcion: Dict[str, Any] = {
            "id": o["id"],
            "subjects": o["subjects"],
            "preferred": o["preferred"],
        }
        if o["why"]:
            opcion["why"] = o["why"]
        opcion["blocks"] = o["blocks"]
        opciones.append(opcion)
    return {
        "term": periodo["periodo"],
        "editable": bool(periodo["editable"]),
        "updatedAt": _iso(guardadas["updated_at"]),
        "options": opciones,
    }


def _validar_opciones(body: OptionsRequest) -> List[Dict[str, Any]]:
    """Las opciones de `body` ya limpias, o la excepción de lo que no cumple.

    400 con lo mal formado o repetido (ids, códigos, tope de horarios); 422 con
    lo que rompe una regla del horario (preferido, `why`, clases fuera del
    horario, códigos que no son del horario, clases que se montan). Lo que se
    revisa contra la lista de materias (códigos, equivalentes, créditos) lo
    hace el guardado, dentro de su transacción."""
    if len(body.options) > MAX_OPTIONS:
        raise HTTPException(status_code=400, detail=f"Hay como máximo {MAX_OPTIONS} horarios.")
    limpias: List[Dict[str, Any]] = []
    ids: set[str] = set()
    for opcion in body.options:
        opcion_id = opcion.id.strip()
        if not opcion_id or len(opcion_id) > MAX_OPTION_ID:
            raise HTTPException(
                status_code=400,
                detail=f"El id de un horario va de 1 a {MAX_OPTION_ID} caracteres.",
            )
        if opcion_id in ids:
            raise HTTPException(status_code=400, detail=f"El horario {opcion_id} está repetido.")
        ids.add(opcion_id)

        materias = [c.strip() for c in opcion.subjects]
        if any(not c for c in materias):
            raise HTTPException(status_code=400, detail=f"El horario {opcion_id} tiene un código vacío.")
        if len(materias) > MAX_PLAN_SUBJECTS:
            raise HTTPException(
                status_code=400,
                detail=f"Un horario tiene como máximo {MAX_PLAN_SUBJECTS} materias.",
            )
        for codigo in set(materias):
            if materias.count(codigo) > 1:
                raise HTTPException(
                    status_code=400,
                    detail=f"La materia {codigo} está repetida en el horario {opcion_id}.",
                )

        por_que = (opcion.why or "").strip() or None
        if por_que is not None and len(por_que) > MAX_WHY:
            raise HTTPException(
                status_code=422,
                detail=f"El porqué del horario {opcion_id} pasa de {MAX_WHY} caracteres.",
            )

        bloques: List[Dict[str, Any]] = []
        for b in opcion.blocks:
            codigo = b.code.strip()
            if b.kind not in BLOCK_KINDS:
                raise HTTPException(
                    status_code=422,
                    detail=f"El tipo de clase {b.kind} no existe: usa {' o '.join(BLOCK_KINDS)}.",
                )
            if not FIRST_DAY <= b.day <= LAST_DAY:
                raise HTTPException(
                    status_code=422,
                    detail=f"Las clases van de lunes a sábado (día {b.day} en {codigo}).",
                )
            if b.hours < 1 or b.start < FIRST_HOUR or b.start + b.hours > END_HOUR:
                raise HTTPException(
                    status_code=422,
                    detail=f"Las clases van de {FIRST_HOUR}:00 a {END_HOUR}:00 ({codigo}, {b.start}:00 por {b.hours} h).",
                )
            if codigo not in materias:
                raise HTTPException(
                    status_code=422,
                    detail=f"La clase de {codigo} no es de una materia del horario {opcion_id}.",
                )
            bloques.append({"code": codigo, "kind": b.kind, "day": b.day, "start": b.start, "hours": b.hours})
        # Dos clases del mismo día no se montan (sus horas son [inicio, inicio + horas)).
        for i, a in enumerate(bloques):
            for b in bloques[i + 1 :]:
                if a["day"] == b["day"] and a["start"] < b["start"] + b["hours"] and b["start"] < a["start"] + a["hours"]:
                    raise HTTPException(
                        status_code=422,
                        detail=f"En el horario {opcion_id}, {a['code']} y {b['code']} se montan el mismo día.",
                    )
        limpias.append(
            {"id": opcion_id, "subjects": materias, "preferred": opcion.preferred, "why": por_que, "blocks": bloques}
        )

    preferidas = sum(1 for o in limpias if o["preferred"])
    if limpias and preferidas != 1:
        raise HTTPException(
            status_code=422,
            detail="Un solo horario va como preferido.",
        )
    return limpias


@router.get("/{term}/options")
async def get_options(term: str, user: dict = Depends(require_user)):
    """Los horarios de quien tiene la sesión, en su orden; 404 si no tiene."""
    uid = _user_id(user)
    periodo = await _periodo(term)
    guardadas = await run_in_threadpool(repository.get_student_options, uid, periodo["id"])
    if not guardadas["options"]:
        raise HTTPException(status_code=404, detail="No hay horarios guardados en este período.")
    return _opciones_respuesta(periodo, guardadas)


@router.put("/{term}/options")
async def put_options(term: str, body: OptionsRequest, user: dict = Depends(require_user)):
    """Reemplaza todos los horarios de quien tiene la sesión y los devuelve como
    el GET (con la lista vacía, los borra; el GET da 404 después).

    Revisa el período abierto (409), la forma de los horarios (400/422, ver
    `_validar_opciones`) y, dentro de la transacción del guardado, las materias
    de la lista, los equivalentes y hasta 20 créditos por horario (422). Un
    guardado rechazado no deja nada a medias. Repetirlo no cambia el resultado."""
    uid = _user_id(user)
    periodo = await _periodo(term)
    if not periodo["editable"]:
        raise _no_editable(periodo)
    opciones = _validar_opciones(body)
    try:
        await run_in_threadpool(
            repository.replace_student_options, uid, periodo["id"], opciones, MAX_PLAN_CREDITS
        )
    except repository.PlanningTermNotEditable:
        raise _no_editable(periodo)
    except repository.PlanSubjectsNotInList as e:
        raise HTTPException(
            status_code=422,
            detail=f"Estas materias no están en la lista de {periodo['etiqueta']}: {', '.join(e.codigos)}.",
        )
    except repository.OptionEquivalentSubjects as e:
        raise HTTPException(
            status_code=422,
            detail=f"{e.codigo_a} y {e.codigo_b} son la misma materia: deja solo una en el horario {e.opcion_id}.",
        )
    except repository.OptionOverCreditLimit as e:
        raise HTTPException(
            status_code=422,
            detail=f"El horario {e.opcion_id} pasa del tope de {MAX_PLAN_CREDITS} créditos ({_numero(e.total)}).",
        )
    guardadas = await run_in_threadpool(repository.get_student_options, uid, periodo["id"])
    return _opciones_respuesta(periodo, guardadas)
