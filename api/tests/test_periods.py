"""Periodos del Inicio (§8): semana ISO, mes, año, total y comparación con el mismo tramo."""
from datetime import date as d

from app.domain.periods import compare_range, period_range

T = d(2026, 11, 13)  # viernes


def test_semana_iso():
    assert period_range("week", T, d(2025, 1, 1), T) == (d(2026, 11, 9), d(2026, 11, 15))


def test_semana_que_cruza_de_anio():
    assert period_range("week", d(2027, 1, 1), d(2025, 1, 1), d(2027, 1, 1)) == (d(2026, 12, 28), d(2027, 1, 3))


def test_mes_y_anio_y_total():
    assert period_range("month", T, d(2025, 1, 1), T) == (d(2026, 11, 1), d(2026, 11, 30))
    assert period_range("year", T, d(2025, 1, 1), T) == (d(2026, 1, 1), d(2026, 12, 31))
    assert period_range("total", T, d(2025, 3, 4), T) == (d(2025, 3, 4), T)


def test_comparacion_del_periodo_en_curso_mismos_dias():
    assert compare_range("week", d(2026, 11, 9), d(2026, 11, 15), T) == (d(2026, 11, 2), d(2026, 11, 6))
    assert compare_range("month", d(2026, 11, 1), d(2026, 11, 30), T) == (d(2026, 10, 1), d(2026, 10, 13))
    assert compare_range("year", d(2026, 1, 1), d(2026, 12, 31), T) == (d(2025, 1, 1), d(2025, 11, 13))


def test_comparacion_de_periodo_cerrado_entero():
    assert compare_range("month", d(2026, 10, 1), d(2026, 10, 31), T) == (d(2026, 9, 1), d(2026, 9, 30))
    assert compare_range("week", d(2026, 11, 2), d(2026, 11, 8), T) == (d(2026, 10, 26), d(2026, 11, 1))
    assert compare_range("total", d(2025, 1, 1), T, T) is None


def test_dia_31_contra_mes_de_30_y_29_de_febrero():
    assert compare_range("month", d(2026, 12, 1), d(2026, 12, 31), d(2026, 12, 31)) == (d(2026, 11, 1), d(2026, 11, 30))
    assert compare_range("month", d(2026, 3, 1), d(2026, 3, 31), d(2026, 3, 30)) == (d(2026, 2, 1), d(2026, 2, 28))
    assert compare_range("year", d(2028, 1, 1), d(2028, 12, 31), d(2028, 2, 29)) == (d(2027, 1, 1), d(2027, 2, 28))
