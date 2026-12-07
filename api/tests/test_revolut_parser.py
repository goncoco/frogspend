from dataclasses import replace
from datetime import date, time
from decimal import Decimal
from pathlib import Path

import pytest

from app.importing import revolut
from app.importing.base import ParserError, compute_dedup_hashes

FIXTURE = (Path(__file__).parent / "fixtures" / "revolut_sample.csv").read_bytes()


def test_sniff_detecta_cabecera():
    assert revolut.sniff(FIXTURE[:4096])
    assert not revolut.sniff(b"Fecha;Concepto;Importe\n")


def test_solo_importa_completed():
    rows = revolut.parse(FIXTURE)
    # 9 filas en el fichero: 1 PENDING y 1 REVERTED se descartan
    assert len(rows) == 7
    assert all("Restaurante La Plaza" not in r.description_raw for r in rows)
    assert all("Duplicated Charge" not in r.description_raw for r in rows)


def test_importe_neto_incluye_comision():
    rows = revolut.parse(FIXTURE)
    atm = next(r for r in rows if "ATM" in r.description_raw)
    # Amount -50.00, Fee 1.00 → neto -51.00 (cuadra con el balance del banco)
    assert atm.amount == Decimal("-51.00")
    assert atm.amount_eur == Decimal("-51.00")


def test_revolut_conserva_hora():
    rows = revolut.parse(FIXTURE)
    assert rows[0].booked_time == time(9, 12, 44)  # la hora en que pagaste: Started Date de la primera fila


def test_revolut_fecha_de_pago_y_de_cargo():
    """La app de Revolut enseña cuándo pagaste (Started Date); las cuentas y la huella siguen con
    cuándo se cerró el cargo (Completed Date), que suele ser el día siguiente."""
    rows = revolut.parse(FIXTURE)
    assert rows[0].paid_on == date(2026, 7, 1) and rows[0].booked_at == date(2026, 7, 1)


def test_pago_de_noche_se_cierra_al_dia_siguiente():
    csv = (
        "Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance\n"
        "CARD_PAYMENT,Current,2025-12-31 21:47:10,2026-01-01 06:12:00,Mercadona,-23.45,0.00,EUR,COMPLETED,476.55\n"
    ).encode()
    [row] = revolut.parse(csv)
    assert row.paid_on == date(2025, 12, 31) and row.booked_time == time(21, 47, 10)
    assert row.booked_at == date(2026, 1, 1)


def test_la_hora_no_cambia_la_huella():
    con_hora = revolut.parse(FIXTURE)
    sin_hora = [replace(r, booked_time=None) for r in revolut.parse(FIXTURE)]
    compute_dedup_hashes("revolut", con_hora)
    compute_dedup_hashes("revolut", sin_hora)
    assert [r.dedup_hash for r in con_hora] == [r.dedup_hash for r in sin_hora]


def test_fechas_y_signos():
    rows = revolut.parse(FIXTURE)
    topup = next(r for r in rows if "Payment from" in r.description_raw)
    assert topup.booked_at == date(2026, 7, 2)
    assert topup.amount == Decimal("300.00")


def test_cabecera_inesperada_falla_ruidosamente():
    malo = b"Type,Product,Fecha,Description,Amount\nCARD_PAYMENT,Current,2026-01-01,x,-1\n"
    with pytest.raises(ParserError, match="cabecera inesperada"):
        revolut.parse(malo)


def test_estado_desconocido_falla_ruidosamente():
    contenido = FIXTURE.decode().replace("COMPLETED", "WEIRD_STATE", 1).encode()
    with pytest.raises(ParserError, match="estado desconocido"):
        revolut.parse(contenido)


def test_divisa_no_eur_falla_ruidosamente():
    contenido = FIXTURE.decode().replace(",EUR,COMPLETED,476.55", ",USD,COMPLETED,476.55").encode()
    with pytest.raises(ParserError, match="EUR"):
        revolut.parse(contenido)


def test_variante_es_es():
    fixture_es = (Path(__file__).parent / "fixtures" / "revolut_es_sample.csv").read_bytes()
    assert revolut.sniff(fixture_es[:4096])
    rows = revolut.parse(fixture_es)
    # 4 filas: 1 DEVUELTO se descarta
    assert len(rows) == 3
    savings = next(r for r in rows if "Savings" in r.description_raw)
    # Comisión 1.00 sobre -100.00 → neto -101.00
    assert str(savings.amount) == "-101.00"
