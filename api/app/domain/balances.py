"""Saldo por persona y gasto por categoría (§7, §8). Se calculan siempre; nada los guarda.

Saldo: positivo = te debe, negativo = le debes.
    saldo(p) = −Σ asignaciones owed y person_payment de p + Σ entradas de p
Gasto de una categoría:
    −Σ asignaciones mine e invited de sus gastos
    −Σ asignaciones mine de sus devoluciones
    −Σ entradas paid_for_me, forgiven y treated
Las asignaciones llevan el signo del movimiento y las entradas el del saldo, por eso
los signos. adjustment (Ajustar cuentas) no toca el gasto. Solo cuentan los movimientos
clasificados, por su fecha; las entradas, por la suya. Una entrada y su anulación suman 0.
Excepcional es la parte de los gastos marcados; devoluciones y entradas son siempre normal.
"""
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, case, cast, func, literal, select
from sqlalchemy.orm import Session

from app.models import Allocation, AllocationKind, Person, PersonEntry, PersonEntryKind, Transaction, TxStatus, TxType

_ZERO = Decimal("0")
_PERSON_KINDS = (AllocationKind.owed, AllocationKind.person_payment)
_SPENDING_ENTRIES = (PersonEntryKind.paid_for_me, PersonEntryKind.forgiven, PersonEntryKind.treated)


def _classified():
    return select().select_from(Allocation).join(Transaction, Transaction.id == Allocation.transaction_id).where(
        Transaction.status == TxStatus.classified
    )


def balances(db: Session) -> dict[uuid.UUID, Decimal]:
    out = {pid: _ZERO for pid in db.scalars(select(Person.id))}
    for pid, total in db.execute(
        _classified()
        .add_columns(Allocation.person_id, -func.sum(Allocation.amount))
        .where(Allocation.kind.in_(_PERSON_KINDS))
        .group_by(Allocation.person_id)
    ):
        out[pid] += total
    for pid, total in db.execute(
        select(PersonEntry.person_id, func.sum(PersonEntry.amount)).group_by(PersonEntry.person_id)
    ):
        out[pid] += total
    return out


def balance(db: Session, person_id: uuid.UUID) -> Decimal:
    alloc = db.scalar(
        _classified()
        .add_columns(-func.sum(Allocation.amount))
        .where(Allocation.kind.in_(_PERSON_KINDS), Allocation.person_id == person_id)
    )
    entries = db.scalar(select(func.sum(PersonEntry.amount)).where(PersonEntry.person_id == person_id))
    return (alloc or _ZERO) + (entries or _ZERO)


def invited_totals(db: Session, person_id: uuid.UUID, today: date) -> dict[str, Decimal]:
    """Lo que le has invitado este mes, este año y en total, por la fecha del movimiento."""
    month, year = today.replace(day=1), today.replace(month=1, day=1)
    row = db.execute(
        _classified()
        .add_columns(
            -func.sum(Allocation.amount).filter(Transaction.booked_at >= month),
            -func.sum(Allocation.amount).filter(Transaction.booked_at >= year),
            -func.sum(Allocation.amount),
        )
        .where(Allocation.kind == AllocationKind.invited, Allocation.person_id == person_id)
    ).one()
    return {k: v or _ZERO for k, v in zip(("month", "year", "total"), row)}


@dataclass(frozen=True)
class Split:
    """Gasto de una categoría (o de un mes): la parte excepcional y el resto."""
    normal: Decimal
    exceptional: Decimal

    @property
    def total(self) -> Decimal:
        return self.normal + self.exceptional


@dataclass(frozen=True)
class Pending:
    count: int
    out: Decimal  # lo que sale, sea gasto o un traspaso: aún no se sabe
    in_: Decimal


@dataclass(frozen=True)
class Month:
    month: date
    normal: Decimal
    exceptional: Decimal
    income: Decimal
    pending: int

    @property
    def saving(self) -> Decimal:
        return self.income - self.normal - self.exceptional


def _spending(db: Session, date_from: date, date_to: date, tx_key, entry_key):
    """(clave, excepcional, importe) de las tres fuentes del gasto, agrupadas por la clave.

    Excepcional es solo la parte de gastos marcados: las devoluciones y las entradas de
    persona no tienen la marca y cuentan como normal (decisión de diseño, paso 5)."""
    in_period = Transaction.booked_at.between(date_from, date_to)
    expenses = (
        _classified()
        .add_columns(tx_key, Transaction.is_exceptional, -func.sum(Allocation.amount))
        .where(in_period, Transaction.type == TxType.expense,
               Allocation.kind.in_((AllocationKind.mine, AllocationKind.invited)))
        .group_by(tx_key, Transaction.is_exceptional)
    )
    refunds = (
        _classified()
        .add_columns(tx_key, literal(False), -func.sum(Allocation.amount))
        .where(in_period, Transaction.type == TxType.income, Transaction.is_refund, Allocation.kind == AllocationKind.mine)
        .group_by(tx_key)
    )
    entries = (
        select(entry_key, literal(False), -func.sum(PersonEntry.amount))
        .where(PersonEntry.date.between(date_from, date_to), PersonEntry.kind.in_(_SPENDING_ENTRIES))
        .group_by(entry_key)
    )
    for stmt in (expenses, refunds, entries):
        for key, exceptional, total in db.execute(stmt):
            if key is not None:
                yield key, exceptional, total


def _income(date_from: date, date_to: date):
    """Ingresos de verdad: sin pagos de personas ni devoluciones."""
    return _classified().where(
        Transaction.booked_at.between(date_from, date_to), Transaction.type == TxType.income,
        Transaction.is_refund.is_(False), Allocation.kind == AllocationKind.mine,
    )


def spending_split(db: Session, date_from: date, date_to: date) -> dict[uuid.UUID, Split]:
    acc: dict[uuid.UUID, list[Decimal]] = defaultdict(lambda: [_ZERO, _ZERO])
    for category_id, exceptional, total in _spending(db, date_from, date_to, Transaction.category_id, PersonEntry.category_id):
        acc[category_id][1 if exceptional else 0] += total
    return {k: Split(n, e) for k, (n, e) in acc.items()}


def spending_by_category(db: Session, date_from: date, date_to: date) -> dict[uuid.UUID, Decimal]:
    return {k: v.total for k, v in spending_split(db, date_from, date_to).items()}


def income_total(db: Session, date_from: date, date_to: date) -> Decimal:
    return db.scalar(_income(date_from, date_to).add_columns(func.sum(Allocation.amount))) or _ZERO


def pending_totals(db: Session, date_from: date, date_to: date) -> Pending:
    """Pendientes del periodo por fecha del movimiento. No suman en ninguna cifra, solo en el aviso."""
    count, out, in_ = db.execute(
        select(
            func.count(),
            func.sum(case((Transaction.amount_eur < 0, -Transaction.amount_eur))),
            func.sum(case((Transaction.amount_eur > 0, Transaction.amount_eur))),
        ).where(Transaction.status == TxStatus.pending, Transaction.booked_at.between(date_from, date_to))
    ).one()
    return Pending(count, out or _ZERO, in_ or _ZERO)


def _month_of(col):
    return cast(func.date_trunc("month", col), Date)


def monthly(db: Session, date_from: date, date_to: date) -> list[Month]:
    """Un elemento por mes natural entre las dos fechas, con ceros en los meses vacíos."""
    spend: dict[date, list[Decimal]] = defaultdict(lambda: [_ZERO, _ZERO])
    for month, exceptional, total in _spending(db, date_from, date_to, _month_of(Transaction.booked_at), _month_of(PersonEntry.date)):
        spend[month][1 if exceptional else 0] += total
    month_tx = _month_of(Transaction.booked_at)
    income = dict(db.execute(_income(date_from, date_to).add_columns(month_tx, func.sum(Allocation.amount)).group_by(month_tx)).all())
    pending = dict(db.execute(
        select(month_tx, func.count())
        .where(Transaction.status == TxStatus.pending, Transaction.booked_at.between(date_from, date_to))
        .group_by(month_tx)
    ).all())
    out, m = [], date_from.replace(day=1)
    while m <= date_to:
        normal, exceptional = spend.get(m, (_ZERO, _ZERO))
        out.append(Month(m, normal, exceptional, income.get(m, _ZERO), pending.get(m, 0)))
        m = date(m.year + m.month // 12, m.month % 12 + 1, 1)
    return out
