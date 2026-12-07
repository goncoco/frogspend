"""Parser del CSV de imagin/CaixaBank.

Verificado contra un export real (extractDocument, ago-2026):
- Separador ';', cabecera exacta: Concepto;Fecha;Importe;Saldo
- Fechas DD/MM/YYYY
- Importes en formato español con sufijo de divisa: "-12,57EUR", "9.869,66EUR"
  (punto de miles, coma decimal)
- Sin columna de estado: todo lo exportado está liquidado
- Orden cronológico descendente (da igual para el import; el dedup usa
  ordinal por tupla-día en orden de fichero, que el banco mantiene estable)

Cualquier desviación (cabecera, fecha, importe sin sufijo EUR) falla
ruidosamente: nunca se importan en silencio datos mal interpretados.
"""
import csv
import io
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.importing.base import ParsedRow, ParserError

EXPECTED_HEADER = ["Concepto", "Fecha", "Importe", "Saldo"]

_AMOUNT = re.compile(r"^(-?[\d.]+,\d{2})([A-Z]{3})$")


def sniff(head: bytes) -> bool:
    try:
        first = head.decode("utf-8-sig").splitlines()[0]
    except (UnicodeDecodeError, IndexError):
        return False
    return [c.strip() for c in first.split(";")] == EXPECTED_HEADER


def _parse_amount(text: str, line: int) -> tuple[Decimal, str]:
    m = _AMOUNT.match(text.strip())
    if m is None:
        raise ParserError(f"Línea {line}: importe con formato inesperado {text!r}. No se importa nada.")
    number, currency = m.groups()
    try:
        value = Decimal(number.replace(".", "").replace(",", "."))
    except InvalidOperation as e:
        raise ParserError(f"Línea {line}: importe inválido {text!r}") from e
    return value, currency


def parse(content: bytes) -> list[ParsedRow]:
    text = content.decode("utf-8-sig")
    reader = csv.reader(io.StringIO(text), delimiter=";")
    try:
        header = [c.strip() for c in next(reader)]
    except StopIteration:
        raise ParserError("CSV de imagin vacío.") from None
    if header != EXPECTED_HEADER:
        raise ParserError(
            f"CSV de imagin con cabecera inesperada: {header}. Se esperaba: {EXPECTED_HEADER}. No se importa nada."
        )

    rows: list[ParsedRow] = []
    for i, raw in enumerate(reader, start=2):
        if not raw or (len(raw) == 1 and not raw[0].strip()):
            continue  # línea en blanco final
        if len(raw) != 4:
            raise ParserError(f"Línea {i}: {len(raw)} campos, se esperaban 4. No se importa nada.")
        concepto, fecha, importe, _saldo = (c.strip() for c in raw)

        try:
            booked = datetime.strptime(fecha, "%d/%m/%Y").date()
        except ValueError as e:
            raise ParserError(f"Línea {i}: fecha inválida {fecha!r}: {e}") from e

        amount, currency = _parse_amount(importe, i)
        if currency != "EUR":
            raise ParserError(
                f"Línea {i}: divisa {currency!r} en cuenta imagin (se esperaba EUR). "
                "Revisar el export antes de importar (§14.3)."
            )

        rows.append(
            ParsedRow(
                booked_at=booked,
                amount=amount,
                currency=currency,
                amount_eur=amount,
                description_raw=concepto,
            )
        )

    if not rows:
        raise ParserError("CSV de imagin sin movimientos. ¿Export incorrecto?")
    return rows
