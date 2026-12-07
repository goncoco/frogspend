"""API del gestor de finanzas.

Todos los endpoints (salvo /health) van bajo token estático en header
X-API-Token: defensa en profundidad aunque solo se escuche en el tailnet.
El frontend compilado se sirve como estáticos desde la propia API.

Paso 2 de la v2: los endpoints de escritura de clasificación de la v1 se han
quitado (no generaban eventos ni asignaciones). Los nuevos llegan en el paso 3.
"""
from datetime import date
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Security, UploadFile
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.importing.base import ParserError
from app.domain.categories import look
from app.domain.hints import HintRow, compute_hints, hint_key
from app.domain.people import person_proposal
from app.models import Account, Category, PersonAlias, Transaction, TxStatus, TxType
from app.pipeline.rules_engine import RuleDef
from app.pipeline.normalize import concept_of
from app.pipeline.run import active_defs, run_import, winner
from app.routers import categories as categories_router
from app.routers import classify as classify_router
from app.routers import history as history_router
from app.routers import banks as banks_router
from app.routers import home as home_router
from app.routers import persons as persons_router
from app.routers import rules as rules_router

app = FastAPI(title="finanzas", version="0.3.0")

_token_header = APIKeyHeader(name="X-API-Token", auto_error=False)


def require_token(token: str | None = Security(_token_header)) -> None:
    if not settings.api_token:
        raise HTTPException(500, "API_TOKEN no configurado en el servidor")
    if token != settings.api_token:
        raise HTTPException(401, "Token inválido")


_USER_ERRORS = {"23514", "23P01"}  # check_violation, exclusion_violation
# unique_violation en estas restricciones: la API ya comprueba antes con su mensaje, así que si llega aquí
# es que otra petición se adelantó (dos toques seguidos). Es un 409. Cualquier otra unicidad rota (la
# huella de un movimiento, la clave de una categoría) es un fallo de verdad y sigue siendo un 500.
_RACE = "23505"
_RACE_CONSTRAINTS = {
    "categories_name_key", "ux_rules_exact", "persons_name_key", "ux_persons_name_ci",
    "person_aliases_alias_norm_key", "person_entries_reverts_entry_id_key", "bulk_changes_reverts_bulk_id_key",
}


@app.exception_handler(DBAPIError)
async def invariant_violation(request: Request, exc: DBAPIError) -> JSONResponse:
    """Los invariantes de la migración 0002 que puede romper una petición (Σ asignaciones,
    máximo de categorías de gasto, periodos de canal solapados) son un 422 con su mensaje.
    Cualquier otro error de BBDD, incluido tocar el historial append-only, sigue siendo un 500."""
    diag = getattr(exc.orig, "diag", None)
    if getattr(exc.orig, "sqlstate", None) == _RACE and getattr(diag, "constraint_name", None) in _RACE_CONSTRAINTS:
        return JSONResponse(status_code=409, content={"detail": "Eso acaba de cambiar. Vuelve a intentarlo."})
    if getattr(exc.orig, "sqlstate", None) in _USER_ERRORS and diag is not None:
        return JSONResponse(status_code=422, content={"detail": diag.message_primary})
    raise exc


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/import", dependencies=[Depends(require_token)])
async def import_file(file: UploadFile, db: Session = Depends(get_db)) -> dict:
    content = await file.read()
    try:
        return run_import(db, content, file.filename)
    except ParserError as e:
        # Regla 3: fallo ruidoso. El aviso por ntfy llega en el paso 7.
        raise HTTPException(422, str(e)) from e


@app.get("/categories", dependencies=[Depends(require_token)])
def list_categories(db: Session = Depends(get_db)) -> list[dict]:
    stmt = select(Category).where(Category.active).order_by(Category.kind, Category.position)
    return [
        {"id": str(c.id), "key": c.key, "name": c.name, "kind": c.kind.value, "position": c.position, **look(c)}
        for c in db.scalars(stmt)
    ]


@app.get("/accounts", dependencies=[Depends(require_token)])
def list_accounts(db: Session = Depends(get_db)) -> list[dict]:
    """Cada cuenta con su último movimiento: desde ahí hay que exportar el próximo CSV (§5.3)."""
    last = dict(db.execute(select(Transaction.account_id, func.max(Transaction.booked_at)).group_by(Transaction.account_id)).all())
    return [
        {"name": a.name, "last_booked_at": last[a.id].isoformat() if a.id in last else None}
        for a in db.scalars(select(Account).order_by(Account.name))
    ]


@app.get("/transactions", dependencies=[Depends(require_token)])
def list_transactions(
    db: Session = Depends(get_db),
    from_: date | None = None,
    to: date | None = None,
    q: str | None = None,
    status: TxStatus | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict]:
    stmt = select(Transaction).order_by(Transaction.booked_at.desc(), Transaction.created_at.desc())
    if from_:
        stmt = stmt.where(Transaction.booked_at >= from_)
    if to:
        stmt = stmt.where(Transaction.booked_at <= to)
    if q:
        stmt = stmt.where(Transaction.description_raw.ilike(f"%{q}%"))
    if status:
        stmt = stmt.where(Transaction.status == status)
    stmt = stmt.limit(min(limit, 500)).offset(offset)
    return [_tx_out(t, db) for t in db.scalars(stmt)]


@app.get("/review/pending", dependencies=[Depends(require_token)])
def review_pending(db: Session = Depends(get_db), limit: int = 500) -> list[dict]:
    """Pendientes en el orden de la pantalla Clasificar: del más antiguo al más reciente (§6.3)."""
    stmt = (
        select(Transaction)
        .where(Transaction.status == TxStatus.pending)
        .order_by(func.coalesce(Transaction.paid_on, Transaction.booked_at), Transaction.booked_time.nulls_last(), Transaction.created_at)
        .limit(min(limit, 1000))
    )
    pending = db.scalars(stmt).all()
    accounts = {a.id: a.name for a in db.scalars(select(Account))}
    rows = [
        HintRow(id=r.id, key=hint_key(r.description_raw), booked_at=r.booked_at, seq=i,
                classified=r.status == TxStatus.classified, type=r.type, category_id=r.category_id,
                is_refund=r.is_refund)
        for i, r in enumerate(db.execute(
            select(Transaction.id, Transaction.description_raw, Transaction.booked_at, Transaction.status,
                   Transaction.type, Transaction.category_id, Transaction.is_refund)
            .order_by(Transaction.created_at, Transaction.id)
        ))
    ]
    by_id = {r.id: r for r in rows}
    hints = compute_hints([by_id[t.id] for t in pending], rows)
    aliases = [(a.person_id, a.alias_norm) for a in db.scalars(select(PersonAlias))]
    defs = active_defs(db)
    # Por concepto y signo: una regla de gasto no tiene nada que decir de un ingreso (una devolución)
    with_amount: dict[tuple[str, TxType], RuleDef] = {}
    for d in defs:
        if d.amount is not None and d.matcher.get("op") == "iexact":
            with_amount.setdefault((d.matcher["value"].upper(), d.kind), d)
    out = []
    for t in pending:
        item = _tx_out(t, db)
        item["account"] = accounts[t.account_id]
        h = hints[t.id]
        item["hint"] = None if h.seen == 0 else {
            "seen": h.seen,
            "last_type": h.last_type.value if h.last_type else None,
            "last_category_id": str(h.last_category_id) if h.last_category_id else None,
            "last_is_refund": h.last_is_refund,
        }
        # Botones de persona (§6.3): solo en Bizums y transferencias. La pista nunca se aplica sola
        item["person_like"], hint_person = person_proposal(t.description_raw, t.transfer_group, t.counterparty, aliases, t.bank_code)
        item["person_hint"] = str(hint_person) if hint_person else None
        # «Tu regla de este concepto es solo para 2,99 €»: hay regla con otro importe y ninguna gana
        other = with_amount.get((item["concept"], TxType.expense if t.amount_eur < 0 else TxType.income))
        item["rule_amount_mismatch"] = (
            f"{abs(other.amount):.2f}" if other is not None and other.amount != t.amount_eur and winner(defs, t) is None else None
        )
        out.append(item)
    return out


def _tx_out(t: Transaction, db: Session) -> dict:
    category = db.get(Category, t.category_id).name if t.category_id else None
    return {
        "id": str(t.id),
        "booked_at": t.booked_at.isoformat(),
        "booked_time": t.booked_time.isoformat() if t.booked_time else None,
        "paid_on": t.paid_on.isoformat() if t.paid_on else None,
        "amount_eur": str(t.amount_eur),
        "description_raw": t.description_raw,
        "concept": concept_of(t.description_raw),
        "title": t.title,
        "counterparty": t.counterparty,
        "type": t.type.value,
        "category": category,
        "status": t.status.value,
        "is_exceptional": t.is_exceptional,
        "is_refund": t.is_refund,
        "note": t.note,
        "transfer_group": str(t.transfer_group) if t.transfer_group else None,
    }


app.include_router(categories_router.router, dependencies=[Depends(require_token)])
app.include_router(classify_router.router, dependencies=[Depends(require_token)])
app.include_router(rules_router.router, dependencies=[Depends(require_token)])
app.include_router(persons_router.router, dependencies=[Depends(require_token)])
app.include_router(home_router.router, dependencies=[Depends(require_token)])
app.include_router(history_router.router, dependencies=[Depends(require_token)])
app.include_router(banks_router.router, dependencies=[Depends(require_token)])
app.include_router(banks_router.callback_router)  # sin token: el navegador vuelve del banco

# Frontend compilado (si existe): montado al final para no pisar rutas de la API
_static = Path(__file__).parent.parent / "static"
if _static.is_dir():
    app.mount("/", StaticFiles(directory=_static, html=True), name="frontend")
