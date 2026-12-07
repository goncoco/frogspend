"""Parser del CSV de Revolut (export "estado de cuenta" de la app).

Verificado contra un export real (locale es-es, ago-2026): las cabeceras
y los estados vienen traducidos, salvo la columna "State" que queda en inglés.
Se aceptan exactamente las dos variantes (EN y es-es); cualquier otra cabecera
falla ruidosamente (regla innegociable 3).

Decisiones:
- Solo se importan filas COMPLETED/COMPLETADO (§6: pendientes y revertidos se
  descartan; el siguiente export trae la versión definitiva).
- El importe efectivo es Amount - Fee: el CSV separa la comisión, pero el
  balance de la cuenta se mueve por el neto. Así los sumatorios cuadran con
  el balance del banco.
- El CSV liquida en la divisa de la cuenta (EUR): amount_eur = neto (§14.3).
"""
import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.importing.base import ParsedRow, ParserError

HEADER_EN = [
    "Type",
    "Product",
    "Started Date",
    "Completed Date",
    "Description",
    "Amount",
    "Fee",
    "Currency",
    "State",
    "Balance",
]
# es-es real: todo traducido menos "State"
HEADER_ES = [
    "Tipo",
    "Producto",
    "Fecha de inicio",
    "Fecha de finalización",
    "Descripción",
    "Importe",
    "Comisión",
    "Divisa",
    "State",
    "Saldo",
]

_COMPLETED = {"COMPLETED", "COMPLETADO"}
_SKIP = {"PENDING", "PENDIENTE", "REVERTED", "DEVUELTO", "DECLINED", "RECHAZADO", "FAILED", "FALLIDO"}


def _header_of(first_line: str) -> list[str] | None:
    cols = [c.strip() for c in first_line.split(",")]
    if cols == HEADER_EN or cols == HEADER_ES:
        return cols
    return None


def sniff(head: bytes) -> bool:
    try:
        first = head.decode("utf-8-sig").splitlines()[0]
    except (UnicodeDecodeError, IndexError):
        return False
    return _header_of(first) is not None


def parse(content: bytes) -> list[ParsedRow]:
    text = content.decode("utf-8-sig")
    first_line = text.splitlines()[0] if text else ""
    header = _header_of(first_line)
    if header is None:
        raise ParserError(
            f"CSV de Revolut con cabecera inesperada: {first_line!r}. "
            f"Se esperaba la variante EN o es-es. No se importa nada."
        )
    # Se lee por posición con nombres canónicos, válido para ambas variantes
    reader = csv.DictReader(io.StringIO(text), fieldnames=HEADER_EN)
    next(reader)  # descartar la línea de cabecera

    rows: list[ParsedRow] = []
    for i, raw in enumerate(reader, start=2):
        state = (raw["State"] or "").strip().upper()
        if state in _SKIP:
            continue
        if state not in _COMPLETED:
            raise ParserError(f"Línea {i}: estado desconocido {state!r}. No se importa nada.")

        # Completed Date (cierre del cargo) para las cuentas y la huella; Started Date (cuando pagaste,
        # lo que enseña la app de Revolut) para reconocerlo. Un pago de noche se cierra al día siguiente.
        try:
            completed = datetime.strptime(raw["Completed Date"].strip(), "%Y-%m-%d %H:%M:%S")
            started = datetime.strptime(raw["Started Date"].strip(), "%Y-%m-%d %H:%M:%S")
        except (ValueError, AttributeError) as e:
            raise ParserError(f"Línea {i}: fecha inválida {raw['Completed Date']!r} / {raw['Started Date']!r}: {e}") from e

        try:
            amount = Decimal(raw["Amount"].strip())
            fee = Decimal(raw["Fee"].strip() or "0")
        except InvalidOperation as e:
            raise ParserError(f"Línea {i}: importe inválido ({raw['Amount']!r} / {raw['Fee']!r})") from e

        net = (amount - fee).quantize(Decimal("0.01"))
        currency = raw["Currency"].strip().upper()
        if len(currency) != 3:
            raise ParserError(f"Línea {i}: divisa inválida {currency!r}")

        rows.append(
            ParsedRow(
                booked_at=completed.date(),
                booked_time=started.time(),
                paid_on=started.date(),
                amount=net,
                currency=currency,
                # El export por cuenta liquida en la divisa de la cuenta (EUR).
                # Divisa no-EUR → error explícito más abajo: mejor que inventar cambio.
                amount_eur=net,
                description_raw=raw["Description"].strip(),
            )
        )

    if not rows:
        raise ParserError("CSV de Revolut sin ninguna fila completada. ¿Fichero vacío o export incorrecto?")

    non_eur = [r for r in rows if r.currency != "EUR"]
    if non_eur:
        raise ParserError(
            f"{len(non_eur)} filas en divisa != EUR (p. ej. {non_eur[0].currency}). "
            "El parser asume cuenta liquidada en EUR; revisar el export antes de importar (§14.3)."
        )

    return rows
