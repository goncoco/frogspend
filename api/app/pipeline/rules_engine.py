"""Motor de reglas (§6.4): gana la primera que encaja, en el orden de `by_specificity`.

Función pura sobre estructuras simples; la capa de BBDD carga las reglas
activas ordenadas y aplica el resultado.
"""
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass
class RuleDef:
    id: Any
    priority: int
    matcher: dict  # {"field": "description_raw", "op": "icontains", "value": "MERCADONA"}
    category_id: Any
    set_title: str | None = None
    amount: Decimal | None = None  # importe exacto, con signo; None = cualquiera
    kind: Any = None  # TxType de su categoría: una regla solo clasifica movimientos de ese signo


class InvalidRuleError(Exception):
    pass


_ALLOWED_FIELDS = {"description_raw", "counterparty", "title", "normalized"}  # normalized = clean_description


def _matches(matcher: dict, tx_fields: dict[str, str | None]) -> bool:
    field = matcher.get("field")
    op = matcher.get("op")
    value = matcher.get("value")
    if field not in _ALLOWED_FIELDS or not isinstance(value, str):
        raise InvalidRuleError(f"Matcher inválido: {matcher}")

    target = tx_fields.get(field)
    if target is None:
        return False

    if op == "icontains":
        return value.lower() in target.lower()
    if op == "iexact":
        return value.lower() == target.strip().lower()
    if op == "regex":
        try:
            return re.search(value, target, re.IGNORECASE) is not None
        except re.error as e:
            raise InvalidRuleError(f"Regex inválida en regla: {value!r} ({e})") from e
    raise InvalidRuleError(f"Operador desconocido: {op!r}")


def first_match(rules: list[RuleDef], tx_fields: dict) -> RuleDef | None:
    """rules debe venir ya ordenada (`by_specificity`). Una regla con importe solo encaja
    si `tx_fields["amount"]` es exactamente ese importe."""
    for rule in rules:
        if rule.amount is not None and tx_fields.get("amount") != rule.amount:
            continue
        if _matches(rule.matcher, tx_fields):
            return rule
    return None


def by_specificity(rules: list[RuleDef]) -> list[RuleDef]:
    """Las que fijan importe van antes: son más concretas que las que no. Después, por prioridad."""
    return sorted(rules, key=lambda r: (r.amount is None, r.priority))
