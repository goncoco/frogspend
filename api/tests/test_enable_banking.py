"""Adaptador de Enable Banking a ParsedRow (§5.2), con respuestas inventadas."""
import copy
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.importing.base import ParserError, api_dedup_hash
from app.importing.enable_banking import to_parsed_rows

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 11, 28)


def load(name: str) -> list[dict]:
    return json.loads((FIX / f"eb_{name}.json").read_text())


def by_ref(rows):
    return {r.external_id: r for r in rows}


def test_solo_book():
    rows, skipped = to_parsed_rows("revolut", load("revolut"), TODAY)
    assert "rv-0002" not in by_ref(rows)  # PDNG
    assert skipped == 2  # el PDNG y el de hoy


def test_dia_abierto_no_entra():
    rows, _ = to_parsed_rows("revolut", load("revolut"), TODAY)
    assert "rv-0006" not in by_ref(rows)  # value_date == hoy: el día aún no está cerrado
    rows, _ = to_parsed_rows("revolut", load("revolut"), date(2026, 11, 29))
    assert "rv-0006" in by_ref(rows)


def test_signo_por_indicador():
    rows = by_ref(to_parsed_rows("revolut", load("revolut"), TODAY)[0])
    assert rows["rv-0001"].amount == Decimal("-23.45") and rows["rv-0001"].amount_eur == Decimal("-23.45")
    assert rows["rv-0003"].amount == Decimal("20.00")
    assert rows["rv-0001"].currency == "EUR"


def test_counterparty_creditor_si_sale():
    rows = by_ref(to_parsed_rows("revolut", load("revolut"), TODAY)[0])
    assert rows["rv-0001"].counterparty == "MERCADONA VALENCIA WAYLET"  # no «Alex Martin Ruiz», que es el deudor


def test_counterparty_debtor_si_entra():
    rows = by_ref(to_parsed_rows("revolut", load("revolut"), TODAY)[0])
    assert rows["rv-0003"].counterparty == "Ana Garcia Lopez"
    assert rows["rv-0004"].counterparty is None  # traspaso a tu ahorro: sin nombre


def test_external_id_y_bank_code():
    rows = by_ref(to_parsed_rows("revolut", load("revolut"), TODAY)[0])
    assert rows["rv-0003"].bank_code == "TRANSFER"
    assert rows["rv-0001"].booked_time is None


def test_concepto_y_fecha_revolut():
    """Medido el 2026-11-28: value_date coincide con el CSV (98,8 %); el concepto son las líneas unidas."""
    rows = by_ref(to_parsed_rows("revolut", load("revolut"), TODAY)[0])
    assert rows["rv-0001"].booked_at == date(2026, 11, 20)
    assert rows["rv-0001"].description_raw == "MERCADONA VALENCIA WAYLET"
    assert rows["rv-0005"].description_raw == "SKY SHOP LHR Compra en GBP"
    assert rows["rv-0005"].booked_at == date(2026, 11, 24)  # sin value_date: booking_date


def test_fecha_de_pago_revolut_es_booking_date():
    """En Revolut, booking_date va un día antes que la fecha del CSV en 66 de 85: es cuándo pagaste."""
    rows = by_ref(to_parsed_rows("revolut", load("revolut"), TODAY)[0])
    assert rows["rv-0001"].paid_on == date(2026, 11, 19) and rows["rv-0001"].booked_at == date(2026, 11, 20)


def test_imagin_sin_fecha_de_pago_aparte():
    rows = by_ref(to_parsed_rows("imagin", load("imagin"), TODAY)[0])
    assert rows["im-0001"].paid_on is None


def test_concepto_y_fecha_imagin():
    """Medido el 2026-11-29: booking_date y value_date coinciden con el CSV (100 %)."""
    rows = by_ref(to_parsed_rows("imagin", load("imagin"), TODAY)[0])
    assert rows["im-0001"].description_raw == "MERCADONA STA. M"
    assert rows["im-0001"].booked_at == date(2026, 11, 20)
    assert rows["im-0001"].bank_code == "PMNT"


def test_bizum_de_imagin_por_el_punto_y_coma():
    """imagin escribe la persona de un Bizum como «NOMBRE;APELLIDOS» (8 de 8, y 0 de 24 en lo demás).
    El recibido trae la nota de quien paga, sin «BIZUM»: el tipo lo marca el adaptador."""
    rows = by_ref(to_parsed_rows("imagin", load("imagin"), TODAY)[0])
    assert rows["im-0002"].counterparty == "PABLO GIL SANZ"
    assert rows["im-0002"].description_raw == "Cena viernes"
    assert rows["im-0002"].bank_code == "BIZUM"
    assert rows["im-0003"].counterparty == "ANA GARCIA LOPEZ" and rows["im-0003"].bank_code == "BIZUM"
    assert rows["im-0004"].bank_code == "PMNT"  # la nómina: transferencia de una empresa


def test_bizum_en_revolut_no_aplica():
    rows = by_ref(to_parsed_rows("revolut", load("revolut"), TODAY)[0])
    assert rows["rv-0003"].bank_code == "TRANSFER"


@pytest.mark.parametrize("breakage, match", [
    (lambda t: t.pop("entry_reference"), "entry_reference"),
    (lambda t: t["transaction_amount"].update(currency="USD"), "divisa"),
    (lambda t: t.update(credit_debit_indicator="XXXX"), "indicador"),
    (lambda t: t["transaction_amount"].update(amount="diez"), "importe"),
])
def test_forma_rara_es_parser_error(breakage, match):
    txs = copy.deepcopy(load("revolut"))
    breakage(txs[0])
    with pytest.raises(ParserError, match=match):
        to_parsed_rows("revolut", txs, TODAY)


def test_error_no_lleva_datos():
    txs = copy.deepcopy(load("revolut"))
    txs[0]["transaction_amount"]["currency"] = "USD"
    with pytest.raises(ParserError) as exc:
        to_parsed_rows("revolut", txs, TODAY)
    assert "MERCADONA" not in str(exc.value) and "23.45" not in str(exc.value)


def test_api_dedup_hash_estable():
    assert api_dedup_hash("revolut", "rv-0001") == api_dedup_hash("revolut", "rv-0001")
    assert api_dedup_hash("revolut", "rv-0001") != api_dedup_hash("imagin", "rv-0001")
    rows = by_ref(to_parsed_rows("revolut", load("revolut"), TODAY)[0])
    assert rows["rv-0001"].dedup_hash == api_dedup_hash("revolut", "rv-0001")
