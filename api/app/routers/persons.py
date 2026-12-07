"""Pestaña Personas (§7.3): lista con saldo, alta, apodo, nombres del banco y ficha.

El saldo nunca se guarda: lo calcula `app.domain.balances` en cada petición.
"""
import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.domain import balances, clock
from app.domain.categories import look
from app.domain.classify import ClassificationError
from app.domain.entries import AlreadyUndone, EntryIn, create_entry, undo_entry
from app.domain.people import normalize_name
from app.models import Allocation, AllocationKind, Category, Person, PersonAlias, PersonEntry, PersonEntryKind, Transaction, TxStatus
from app.pipeline.normalize import clean_description

router = APIRouter()

_ENTRY_LABEL = {
    PersonEntryKind.adjustment: "Cuentas ajustadas",
    PersonEntryKind.paid_for_me: "Pagó por ti",
    PersonEntryKind.forgiven: "Deuda perdonada",
    PersonEntryKind.treated: "Te invitó",
}
_TIMELINE_ALLOCS = (AllocationKind.owed, AllocationKind.invited, AllocationKind.person_payment)


class PersonIn(BaseModel):
    name: str
    alias: str | None = None


class RenameIn(BaseModel):
    name: str


class AliasIn(BaseModel):
    alias: str


def _money(x: Decimal) -> str:
    return f"{x:.2f}"


def _get_person(db: Session, person_id: uuid.UUID) -> Person:
    p = db.get(Person, person_id)
    if p is None:
        raise HTTPException(404, "Esa persona no existe")
    return p


def _clean_name(db: Session, name: str, exclude: uuid.UUID | None = None) -> str:
    name = " ".join(name.split())
    if not name:
        raise HTTPException(422, "Falta el apodo")
    stmt = select(Person).where(func.lower(Person.name) == name.lower())
    if exclude:
        stmt = stmt.where(Person.id != exclude)
    if db.scalar(stmt) is not None:
        raise HTTPException(422, f"Ya hay una persona que se llama {name}")
    return name


def _add_alias(db: Session, person: Person, alias: str) -> PersonAlias:
    alias = " ".join(alias.split())
    norm = normalize_name(alias)
    if not norm:
        raise HTTPException(422, "Escribe el nombre tal y como sale en el banco")
    owner = db.scalar(select(Person).join(PersonAlias, PersonAlias.person_id == Person.id).where(PersonAlias.alias_norm == norm))
    if owner is not None:
        raise HTTPException(422, f"«{alias}» ya es el nombre en el banco de {owner.name}")
    a = PersonAlias(person_id=person.id, alias=alias, alias_norm=norm)
    db.add(a)
    db.flush()
    return a


def _tx_label(t: Transaction) -> str:
    return t.title or clean_description(t.description_raw)


def timeline(db: Session, person_id: uuid.UUID) -> list[dict]:
    """Lo que ha movido su saldo, de lo más reciente a lo más antiguo. Sin anuladas ni anulaciones."""
    items: list[tuple[date, str, dict]] = []
    rows = db.execute(
        select(Allocation, Transaction)
        .join(Transaction, Transaction.id == Allocation.transaction_id)
        .where(Allocation.person_id == person_id, Allocation.kind.in_(_TIMELINE_ALLOCS),
               Transaction.status == TxStatus.classified)
    ).all()
    for a, t in rows:
        category = db.get(Category, t.category_id) if t.category_id else None
        items.append((t.booked_at, t.created_at.isoformat(), {
            "date": t.booked_at.isoformat(), "label": _tx_label(t), "kind": a.kind.value, "amount": _money(-a.amount),
            "category": category.name if category else None, "category_look": look(category), "entry_id": None, "transaction_id": str(t.id),
        }))
    entries = db.scalars(select(PersonEntry).where(PersonEntry.person_id == person_id)).all()
    hidden = {e.reverts_entry_id for e in entries if e.reverts_entry_id} | {e.id for e in entries if e.reverts_entry_id}
    for e in entries:
        if e.id in hidden:
            continue
        category = db.get(Category, e.category_id) if e.category_id else None
        items.append((e.date, e.created_at.isoformat(), {
            "date": e.date.isoformat(), "label": e.note or _ENTRY_LABEL[e.kind], "kind": e.kind.value,
            "amount": _money(e.amount), "category": category.name if category else None,
            "category_look": look(category), "entry_id": str(e.id), "transaction_id": None,
        }))
    items.sort(key=lambda i: (i[0], i[1]), reverse=True)
    return [i[2] for i in items]


@router.get("/persons")
def list_persons(db: Session = Depends(get_db)) -> list[dict]:
    saldo = balances.balances(db)
    aliases: dict[uuid.UUID, list[str]] = {}
    for a in db.scalars(select(PersonAlias).order_by(PersonAlias.created_at)):
        aliases.setdefault(a.person_id, []).append(a.alias)
    out = []
    for p in db.scalars(select(Person).order_by(Person.name)):
        last = timeline(db, p.id)[:1]
        out.append({
            "id": str(p.id), "name": p.name, "balance": _money(saldo[p.id]), "aliases": aliases.get(p.id, []),
            "last": {"label": last[0]["label"], "date": last[0]["date"]} if last else None,
        })
    return out


@router.post("/persons", status_code=201)
def create_person(body: PersonIn, db: Session = Depends(get_db)) -> dict:
    p = Person(name=_clean_name(db, body.name))
    db.add(p)
    db.flush()
    if body.alias and body.alias.strip():
        _add_alias(db, p, body.alias)
    db.commit()
    return {"id": str(p.id), "name": p.name}


@router.patch("/persons/{person_id}")
def rename_person(person_id: uuid.UUID, body: RenameIn, db: Session = Depends(get_db)) -> dict:
    p = _get_person(db, person_id)
    p.name = _clean_name(db, body.name, exclude=p.id)
    db.commit()
    return {"id": str(p.id), "name": p.name}


@router.post("/persons/{person_id}/aliases", status_code=201)
def add_alias(person_id: uuid.UUID, body: AliasIn, db: Session = Depends(get_db)) -> dict:
    a = _add_alias(db, _get_person(db, person_id), body.alias)
    db.commit()
    return {"id": str(a.id), "alias": a.alias}


@router.delete("/persons/{person_id}/aliases/{alias_id}", status_code=204)
def remove_alias(person_id: uuid.UUID, alias_id: uuid.UUID, db: Session = Depends(get_db)) -> Response:
    a = db.get(PersonAlias, alias_id)
    if a is None or a.person_id != person_id:
        raise HTTPException(404, "Ese nombre del banco no existe")
    db.delete(a)
    db.commit()
    return Response(status_code=204)


@router.get("/persons/{person_id}")
def person_detail(person_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    p = _get_person(db, person_id)
    aliases = db.scalars(select(PersonAlias).where(PersonAlias.person_id == p.id).order_by(PersonAlias.created_at)).all()
    invited = balances.invited_totals(db, p.id, clock.today())
    return {
        "id": str(p.id), "name": p.name, "balance": _money(balances.balance(db, p.id)),
        "aliases": [{"id": str(a.id), "alias": a.alias} for a in aliases],
        "invited": {k: _money(v) for k, v in invited.items()},
        "timeline": timeline(db, p.id),
    }


@router.post("/persons/{person_id}/entries")
def add_entry(person_id: uuid.UUID, body: EntryIn, db: Session = Depends(get_db)) -> dict:
    p = _get_person(db, person_id)
    try:
        e = create_entry(db, p, body)
    except ClassificationError as err:
        raise HTTPException(422, str(err)) from err
    db.commit()
    category = db.get(Category, e.category_id) if e.category_id else None
    return {"entry_id": str(e.id), "balance": _money(balances.balance(db, p.id)),
            "category": category.name if category else None, "category_look": look(category)}


@router.post("/person-entries/{entry_id}/undo")
def undo_person_entry(entry_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    e = db.get(PersonEntry, entry_id)
    if e is None:
        raise HTTPException(404, "Esa entrada no existe")
    try:
        r = undo_entry(db, e)
    except AlreadyUndone as err:
        raise HTTPException(409, str(err)) from err
    db.commit()
    return {"entry_id": str(r.id), "balance": _money(balances.balance(db, e.person_id))}
