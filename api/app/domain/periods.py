"""Periodos del Inicio (§8): semana ISO (lunes a domingo), mes, año y total.

La comparación es con el periodo anterior del mismo tamaño. Si el periodo es el actual,
solo con el mismo tramo transcurrido: del 1 al 13 de noviembre contra del 1 al 13 de
octubre. Si no, a mitad de mes siempre parecería que gastas menos.
"""
from calendar import monthrange
from datetime import date, timedelta
from typing import Literal

Period = Literal["week", "month", "year", "total"]


def _last_day(year: int, month: int) -> int:
    return monthrange(year, month)[1]


def period_range(period: Period, day: date, first_day: date, today: date) -> tuple[date, date]:
    if period == "week":
        start = day - timedelta(days=day.weekday())
        return start, start + timedelta(days=6)
    if period == "month":
        return day.replace(day=1), day.replace(day=_last_day(day.year, day.month))
    if period == "year":
        return date(day.year, 1, 1), date(day.year, 12, 31)
    return first_day, today


def compare_range(period: Period, start: date, end: date, today: date) -> tuple[date, date] | None:
    if period == "total":
        return None
    prev_start, prev_end = period_range(period, start - timedelta(days=1), start, today)
    if not start <= today <= end:
        return prev_start, prev_end
    if period == "week":
        return prev_start, prev_start + (today - start)
    if period == "month":
        return prev_start, prev_start.replace(day=min(today.day, prev_end.day))
    return prev_start, date(prev_start.year, today.month, min(today.day, _last_day(prev_start.year, today.month)))
