"""Historial (§6.5): movimientos clasificados con su estado, su origen y su ficha.

Solo lectura. Reclasificar y deshacer van por los endpoints de Clasificar, que dejan
su evento (regla 4). El periodo se calcula como en el Inicio, con la fecha de Madrid.
"""
import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.domain import clock
from app.domain.history import fold, origin_event, origins, state_out
from app.domain.people import person_proposal
from app.domain.periods import period_range
from app.domain.snapshot import snapshot
from app.pipeline.normalize import concept_of
from app.models import (
    Account, Allocation, AllocationKind, BulkChange, Category, ClassificationEvent, ImportBatch, Person, PersonAlias, Rule,
    Transaction, TxStatus, TxType,
)

router = APIRouter()

HistoryPeriod = Literal["all", "week", "month", "year"]


def _folded(column):
    return func.translate(func.lower(func.coalesce(column, "")), "áéíóúüñàèìòùç", "aeiouunaeiouc")


class Names:
    """Nombres que necesita la salida: categorías (también desactivadas), personas, cuentas y reglas."""

    def __init__(self, db: Session):
        self.categories = {c.id: c for c in db.scalars(select(Category))}
        self.persons = {p.id: p.name for p in db.scalars(select(Person))}
        self.accounts = {a.id: a.name for a in db.scalars(select(Account))}
        self.rules = {str(r.id): r.matcher.get("value") for r in db.scalars(select(Rule))}


def _allocations(db: Session, tx_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[Allocation]]:
    out: dict[uuid.UUID, list[Allocation]] = defaultdict(list)
    for a in db.scalars(select(Allocation).where(Allocation.transaction_id.in_(tx_ids))):
        out[a.transaction_id].append(a)
    return out


def _origin_out(origin: str, names: Names) -> dict:
    if origin.startswith("rule:"):
        rule_id = origin[5:]
        return {"actor": "rule", "rule_id": rule_id, "rule_value": names.rules.get(rule_id)}
    return {"actor": origin, "rule_id": None, "rule_value": None}


def item_out(t: Transaction, allocations: list[Allocation], origin: str, names: Names) -> dict:
    mine = sum((a.amount for a in allocations if a.kind == AllocationKind.mine), Decimal("0"))
    return {
        "id": str(t.id),
        "booked_at": t.booked_at.isoformat(),
        "booked_time": t.booked_time.isoformat() if t.booked_time else None,
        "paid_on": t.paid_on.isoformat() if t.paid_on else None,
        "account": names.accounts[t.account_id],
        "amount_eur": str(t.amount_eur),
        "description_raw": t.description_raw,
        "concept": concept_of(t.description_raw),
        "title": t.title,
        "counterparty": t.counterparty,
        "state": state_out(snapshot(t, allocations), names.categories, names.persons),
        "mine": f"{abs(mine):.2f}",
        "origin": _origin_out(origin, names),
    }


def _first_day(db: Session, today: date) -> date:
    return db.scalar(select(func.min(Transaction.booked_at))) or today


@router.get("/history")
def history(
    db: Session = Depends(get_db),
    period: HistoryPeriod = "all",
    day: date | None = None,
    category: str | None = None,
    account: str | None = None,
    person: uuid.UUID | None = None,
    origin: str | None = None,
    q: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict:
    today = clock.today()
    first = _first_day(db, today)
    stmt = select(Transaction).where(Transaction.status == TxStatus.classified)

    start = end = None
    if period != "all":
        start, end = period_range(period, min(day or today, today), first, today)
        stmt = stmt.where(Transaction.booked_at.between(start, end))
    if category == "transfer":
        stmt = stmt.where(Transaction.type == TxType.transfer)
    elif category:
        try:
            stmt = stmt.where(Transaction.category_id == uuid.UUID(category))
        except ValueError as e:
            raise HTTPException(422, "Categoría no válida") from e
    if account:
        stmt = stmt.join(Account, Account.id == Transaction.account_id).where(Account.name == account)
    if person:
        stmt = stmt.where(
            select(Allocation.id).where(Allocation.transaction_id == Transaction.id, Allocation.person_id == person).exists()
        )
    for word in (q or "").split():
        needle = fold(word)
        stmt = stmt.where(
            _folded(Transaction.description_raw).contains(needle, autoescape=True)
            | _folded(Transaction.title).contains(needle, autoescape=True)
            | _folded(Transaction.counterparty).contains(needle, autoescape=True)
        )
    stmt = stmt.order_by(Transaction.booked_at.desc(), Transaction.booked_time.desc().nulls_last(),
                         Transaction.created_at.desc())

    txs = db.scalars(stmt).all()
    by_tx = origins(db, [t.id for t in txs])
    if origin:
        txs = [t for t in txs if by_tx[t.id] == origin]
    page = txs[offset:offset + limit]
    allocations = _allocations(db, [t.id for t in page])
    names = Names(db)
    return {
        "period": period,
        "from": start.isoformat() if start else None,
        "to": end.isoformat() if end else None,
        "first_day": first.isoformat(),
        "is_current": start is None or start <= today <= end,
        "total": len(txs),
        "items": [item_out(t, allocations[t.id], by_tx[t.id], names) for t in page],
    }


def _event_kind(e: ClassificationEvent) -> str:
    if e.reverts_event_id is not None:
        return "undo"
    return "rule" if e.actor.startswith("rule:") else e.actor


@router.get("/transactions/{tx_id}/detail")
def detail(tx_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    """La ficha: el movimiento con su estado y origen, y sus eventos del más reciente al primero."""
    t = db.get(Transaction, tx_id)
    if t is None:
        raise HTTPException(404, "Ese movimiento no existe")
    names = Names(db)
    events = db.scalars(
        select(ClassificationEvent).where(ClassificationEvent.transaction_id == t.id).order_by(ClassificationEvent.id)
    ).all()
    allocations = _allocations(db, [t.id])[t.id]
    aliases = [(a.person_id, a.alias_norm) for a in db.scalars(select(PersonAlias))]
    like, hint = person_proposal(t.description_raw, t.transfer_group, t.counterparty, aliases, t.bank_code)
    bulk_ids = {e.bulk_id for e in events if e.bulk_id}
    bulks = {b.id: b for b in db.scalars(select(BulkChange).where(BulkChange.id.in_(bulk_ids)))} if bulk_ids else {}
    # Como en history.origins: desactivar una categoría no cambia de quién es el movimiento
    origin, origin_id = origin_event([(e.id, e.actor, e.reverts_event_id) for e in events
                                      if not (e.bulk_id and bulks[e.bulk_id].kind == "deactivate")])
    reason = {"reapply": "reapply", "undo": "undo_bulk", "deactivate": "deactivate"}
    origin_at = next((e.at.isoformat() for e in events if e.id == origin_id), None)
    batch = db.get(ImportBatch, t.import_batch_id) if t.import_batch_id else None
    state = lambda snap: state_out(snap, names.categories, names.persons)  # noqa: E731
    base = item_out(t, allocations, origin, names)
    return {
        "tx": {
            **base,
            "origin": {**base["origin"], "at": origin_at},
            "status": t.status.value,
            "type": t.type.value,
            "person_like": like,
            "person_hint": str(hint) if hint else None,
            "transfer_group": str(t.transfer_group) if t.transfer_group else None,
        },
        "events": [
            {
                "id": e.id,
                "at": e.at.isoformat(),
                "kind": _event_kind(e),
                "reason": reason[bulks[e.bulk_id].kind] if e.bulk_id else None,
                # «Tú, al desactivar Suscripciones»: con el nombre de hoy, aunque la renombrara después
                "reason_category": names.categories[bulks[e.bulk_id].category_id].name
                if e.bulk_id and bulks[e.bulk_id].kind == "deactivate" else None,
                "rule_value": names.rules.get(e.actor[5:]) if e.actor.startswith("rule:") else None,
                "file_name": batch.file_name if e.actor == "import" and batch else None,
                "before": state(e.before) if e.before else None,
                "after": state(e.after),
            }
            for e in reversed(events)
        ],
    }
