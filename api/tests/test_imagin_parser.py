from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.importing import imagin
from app.importing.base import ParserError

FIXTURE = (Path(__file__).parent / "fixtures" / "imagin_sample.csv").read_bytes()


def test_sniff_detecta_cabecera():
    assert imagin.sniff(FIXTURE[:4096])
    assert not imagin.sniff(b"Type,Product,Started Date\n")


def test_parsea_formato_espanol():
    rows = imagin.parse(FIXTURE)
    assert len(rows) == 6
    mercadona = rows[0]
    assert mercadona.booked_at == date(2026, 8, 4)
    assert mercadona.amount == Decimal("-10.50")
    assert mercadona.amount_eur == Decimal("-10.50")
    assert mercadona.currency == "EUR"


def test_separador_de_miles():
    rows = imagin.parse(FIXTURE)
    nomina = next(r for r in rows if "NOMINA" in r.description_raw)
    assert nomina.amount == Decimal("1850.00")


def test_conserva_descripcion_cruda():
    rows = imagin.parse(FIXTURE)
    # El mojibake del banco (PEãA) se conserva tal cual: description_raw no se toca
    assert any("PEãA" in r.description_raw for r in rows)


def test_cabecera_inesperada_falla_ruidosamente():
    with pytest.raises(ParserError, match="cabecera inesperada"):
        imagin.parse(b"Concepto;Fecha;Cantidad;Saldo\nx;01/01/2026;-1,00EUR;0,00EUR\n")


def test_importe_sin_sufijo_divisa_falla():
    with pytest.raises(ParserError, match="formato inesperado"):
        imagin.parse(b"Concepto;Fecha;Importe;Saldo\nx;01/01/2026;-1,00;0,00EUR\n")


def test_divisa_no_eur_falla():
    with pytest.raises(ParserError, match="USD"):
        imagin.parse(b"Concepto;Fecha;Importe;Saldo\nx;01/01/2026;-1,00USD;0,00EUR\n")


def test_fecha_invalida_falla():
    with pytest.raises(ParserError, match="fecha"):
        imagin.parse(b"Concepto;Fecha;Importe;Saldo\nx;2026-01-01;-1,00EUR;0,00EUR\n")
