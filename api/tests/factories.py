"""Constructores mínimos para tests de BBDD."""
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Account, Allocation, AllocationKind, Category, Person, PersonEntry, PersonEntryKind, Transaction, TxStatus, TxType,
)


def account(db: Session, name: str | None = None) -> Account:
    acc = Account(name=name or f"cuenta-{uuid.uuid4().hex[:6]}", bank="Test")
    db.add(acc)
    db.flush()
    return acc


def person(db: Session, name: str | None = None) -> Person:
    p = Person(name=name or f"persona-{uuid.uuid4().hex[:6]}")
    db.add(p)
    db.flush()
    return p


def tx(
    db: Session, amount: str, acc: Account | None = None, allocations: list | None = None,
    description: str = "TEST", booked_at: date = date(2026, 11, 10),
) -> Transaction:
    """Movimiento con sus asignaciones. Por defecto, una `mine` por el importe entero.

    allocations: lista de (kind, importe, persona|None).
    """
    acc = acc or account(db)
    value = Decimal(amount)
    t = Transaction(
        account_id=acc.id,
        booked_at=booked_at,
        amount=value,
        amount_eur=value,
        description_raw=description,
        type=TxType.expense if value < 0 else TxType.income,
        dedup_hash=uuid.uuid4().hex,
    )
    db.add(t)
    db.flush()
    for kind, amt, p in allocations if allocations is not None else [(AllocationKind.mine, amount, None)]:
        db.add(Allocation(transaction_id=t.id, kind=kind, amount=Decimal(amt), person_id=p.id if p else None))
    db.flush()
    return t


def category(db: Session, name: str) -> Category:
    return db.scalar(select(Category).where(Category.name == name))


def classified_tx(
    db: Session, amount: str, category_name: str | None = None, allocations: list | None = None,
    is_refund: bool = False, is_exceptional: bool = False, booked_at: date = date(2026, 11, 10),
) -> Transaction:
    """Movimiento ya clasificado, sin pasar por la API (para tests de cálculo)."""
    t = tx(db, amount, allocations=allocations, booked_at=booked_at)
    t.status = TxStatus.classified
    t.category_id = category(db, category_name).id if category_name else None
    t.is_refund = is_refund
    t.is_exceptional = is_exceptional
    db.flush()
    return t


def person_entry(
    db: Session, p: Person, kind: PersonEntryKind, amount: str, category_name: str | None = None,
    day: date = date(2026, 11, 12),
) -> PersonEntry:
    """Entrada de la ficha, con el importe en la convención del saldo."""
    e = PersonEntry(person_id=p.id, kind=kind, amount=Decimal(amount), date=day,
                    category_id=category(db, category_name).id if category_name else None)
    db.add(e)
    db.flush()
    return e
