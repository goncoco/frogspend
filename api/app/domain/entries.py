"""Acciones de la ficha de una persona (§7.3), como entradas append-only.

Importe en la convención del saldo (positivo = te debe):
- adjustment (Ajustar cuentas): nuevo saldo − saldo actual. No toca el gasto.
- paid_for_me (Pagó por mí): −X, gasto tuyo en la categoría que elijas.
- forgiven (Perdonar deuda): −X, gasto tuyo en la categoría del último gasto con deuda.
- treated (Me invita): +X, resta del gasto en la categoría de lo último que pagó por ti.
Todas con la fecha de hoy en Madrid, para no cambiar meses ya cerrados. Deshacer es
otra entrada igual con el importe cambiado de signo.
"""
import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain import balances, clock
from app.domain.categories import OTROS
from app.domain.classify import ClassificationError, _eur
from app.models import (
    Allocation, AllocationKind, Category, Person, PersonEntry, PersonEntryKind, Transaction, TxStatus, TxType,
)



class EntryIn(BaseModel):
    kind: Literal["adjustment", "paid_for_me", "forgiven", "treated"]
    amount: Decimal | None = None  # en positivo
    target: Decimal | None = None  # solo adjustment: saldo final, con signo
    category_id: uuid.UUID | None = None  # solo paid_for_me
    note: str | None = None


class AlreadyUndone(Exception):
    pass


def _usable(db: Session, category_id: uuid.UUID | None) -> uuid.UUID:
    c = db.get(Category, category_id) if category_id else None
    if c is None or not c.active:
        c = db.scalar(select(Category).where(Category.key == OTROS))
    return c.id


def last_category(db: Session, person_id: uuid.UUID, kind: PersonEntryKind) -> uuid.UUID:
    """Para forgiven: el gasto más reciente con deuda de esa persona. Para treated: lo
    último que pagó por ti. Si no hay o su categoría está desactivada, Otros."""
    if kind == PersonEntryKind.forgiven:
        category_id = db.scalar(
            select(Transaction.category_id)
            .join(Allocation, Allocation.transaction_id == Transaction.id)
            .where(Allocation.person_id == person_id, Allocation.kind == AllocationKind.owed,
                   Transaction.status == TxStatus.classified)
            .order_by(Transaction.booked_at.desc(), Transaction.created_at.desc())
            .limit(1)
        )
    else:
        category_id = db.scalar(
            select(PersonEntry.category_id)
            .where(PersonEntry.person_id == person_id, PersonEntry.kind == PersonEntryKind.paid_for_me,
                   PersonEntry.reverts_entry_id.is_(None))
            .order_by(PersonEntry.date.desc(), PersonEntry.created_at.desc())
            .limit(1)
        )
    return _usable(db, category_id)


def create_entry(db: Session, person: Person, body: EntryIn) -> PersonEntry:
    """Valida y añade la entrada (sin commit). Lanza ClassificationError con el mensaje para la app."""
    saldo = balances.balance(db, person.id)
    kind = PersonEntryKind(body.kind)
    category_id = None
    if kind == PersonEntryKind.adjustment:
        amount = (body.target or Decimal("0")) - saldo
        if amount == 0:
            raise ClassificationError("El saldo ya está en eso")
    else:
        x = body.amount or Decimal("0")
        if x <= 0:
            raise ClassificationError("Pon un importe")
        if kind == PersonEntryKind.paid_for_me:
            c = db.get(Category, body.category_id) if body.category_id else None
            if c is None:
                raise ClassificationError("Falta la categoría")
            if c.kind != TxType.expense or not c.active:
                raise ClassificationError("Hace falta una categoría de gasto")
            amount, category_id = -x, c.id
        elif kind == PersonEntryKind.forgiven:
            if x > saldo:
                raise ClassificationError(f"{person.name} te debe {_eur(max(saldo, Decimal('0')))} €: no puedes perdonar más")
            amount, category_id = -x, last_category(db, person.id, kind)
        else:
            if x > -saldo:
                raise ClassificationError(f"Le debes {_eur(max(-saldo, Decimal('0')))} € a {person.name}: no te puede invitar a más")
            amount, category_id = x, last_category(db, person.id, kind)
    note = " ".join((body.note or "").split()) or None
    e = PersonEntry(person_id=person.id, kind=kind, amount=amount, category_id=category_id, date=clock.today(), note=note)
    db.add(e)
    db.flush()
    return e


def undo_entry(db: Session, entry: PersonEntry) -> PersonEntry:
    already = db.scalar(select(PersonEntry.id).where(PersonEntry.reverts_entry_id == entry.id))
    if entry.reverts_entry_id is not None or already is not None:
        raise AlreadyUndone("Eso ya está deshecho")
    r = PersonEntry(person_id=entry.person_id, kind=entry.kind, amount=-entry.amount, category_id=entry.category_id,
                    date=entry.date, note=entry.note, reverts_entry_id=entry.id)
    db.add(r)
    db.flush()
    return r
