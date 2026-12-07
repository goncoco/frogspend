from datetime import date
from decimal import Decimal

from app.importing.base import ParsedRow
from app.pipeline.channels import Period, split_by_channel

D12, D13 = date(2026, 11, 12), date(2026, 11, 13)
PERIODS = [Period("csv", None, D13), Period("api", D13, None)]


def _row(day):
    return ParsedRow(booked_at=day, amount=Decimal("-1"), currency="EUR", amount_eur=Decimal("-1"), description_raw="X")


def test_csv_conserva_lo_anterior_al_corte():
    kept, discarded = split_by_channel([_row(D12), _row(D13)], PERIODS, "csv")
    assert [r.booked_at for r in kept] == [D12]
    assert discarded == 1


def test_api_conserva_desde_el_corte():
    kept, discarded = split_by_channel([_row(D12), _row(D13)], PERIODS, "api")
    assert [r.booked_at for r in kept] == [D13]
    assert discarded == 1


def test_sin_periodos_descarta_todo():
    kept, discarded = split_by_channel([_row(D12), _row(D13)], [], "csv")
    assert kept == [] and discarded == 2
