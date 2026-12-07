"""Inicio (§8): cifras de un periodo, su comparación y el gasto por mes.

El rango de cada periodo y el de comparación se calculan aquí, con la fecha de Madrid,
para que el móvil solo pinte. Nada se guarda: todo sale de `app.domain.balances`.
"""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.domain import balances, clock
from app.domain.categories import look
from app.domain.periods import Period, compare_range, period_range
from app.models import Category, PersonEntry, Transaction

router = APIRouter()


def _money(x: Decimal) -> str:
    return f"{x:.2f}"


def _first_day(db: Session) -> date | None:
    days = [d for d in (db.scalar(select(func.min(Transaction.booked_at))),
                        db.scalar(select(func.min(PersonEntry.date)))) if d is not None]
    return min(days) if days else None


def _figures(db: Session, start: date, end: date) -> tuple[dict, dict]:
    split = balances.spending_split(db, start, end)
    normal = sum((s.normal for s in split.values()), Decimal("0"))
    exceptional = sum((s.exceptional for s in split.values()), Decimal("0"))
    income = balances.income_total(db, start, end)
    figures = {
        "normal": _money(normal), "exceptional": _money(exceptional), "spending": _money(normal + exceptional),
        "income": _money(income), "saving": _money(income - normal - exceptional),
    }
    return figures, split


@router.get("/home")
def home(period: Period, day: date | None = None, db: Session = Depends(get_db)) -> dict:
    today = clock.today()
    day = min(day or today, today)
    first = _first_day(db) or today
    start, end = period_range(period, day, first, today)

    figures, split = _figures(db, start, end)
    cats = {c.id: c for c in db.scalars(select(Category).where(Category.id.in_(split)))}
    rows = sorted(
        ((cats[k], s) for k, s in split.items() if s.total != 0),
        key=lambda cs: (-cs[1].total, cs[0].position),
    )
    pending = balances.pending_totals(db, start, end)
    summary = {
        **figures,
        "pending": {"count": pending.count, "out": _money(pending.out), "in": _money(pending.in_)},
        "categories": [
            {"id": str(c.id), "name": c.name, **look(c), "normal": _money(s.normal), "exceptional": _money(s.exceptional), "total": _money(s.total)}
            for c, s in rows
        ],
    }

    compare = None
    # Un periodo anterior entero previo a los datos no es «0 €»: es que no hay con qué comparar
    if (rng := compare_range(period, start, end, today)) is not None and rng[1] >= first:
        prev, _ = _figures(db, *rng)
        compare = {"from": rng[0].isoformat(), "to": rng[1].isoformat(), **prev,
                   "pending_count": balances.pending_totals(db, *rng).count}

    months = None
    if period in ("year", "total"):
        months = [
            {"month": m.month.strftime("%Y-%m"), "normal": _money(m.normal), "exceptional": _money(m.exceptional),
             "saving": _money(m.saving), "pending_count": m.pending}
            for m in balances.monthly(db, start, min(end, today))
        ]

    return {
        "period": period, "from": start.isoformat(), "to": end.isoformat(),
        "is_current": start <= today <= end, "first_day": first.isoformat(),
        "summary": summary, "compare": compare, "months": months,
    }
