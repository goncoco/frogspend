"""Qué combinaciones de clasificación acepta la tarjeta (§6.1-6.4). Sin BBDD."""
import uuid
from decimal import Decimal

import pytest

from app.domain.classify import ClassificationError, ClassifyIn, validate
from app.models import TxType

GASTO = Decimal("-80.00")
INGRESO = Decimal("20.00")
CAT = uuid.uuid4()


def body(**kw) -> ClassifyIn:
    return ClassifyIn(**{"type": TxType.expense, "category_id": CAT, **kw})


def test_gasto_con_categoria_de_gasto_vale():
    validate(GASTO, body(), TxType.expense, True)


def test_gasto_excepcional_vale():
    validate(GASTO, body(is_exceptional=True), TxType.expense, True)


def test_gasto_con_categoria_de_ingreso_falla():
    with pytest.raises(ClassificationError, match="gasto"):
        validate(GASTO, body(), TxType.income, True)


def test_gasto_marcado_como_ingreso_falla():
    with pytest.raises(ClassificationError):
        validate(GASTO, body(type=TxType.income), TxType.income, True)


def test_ingreso_con_categoria_de_ingreso_vale():
    validate(INGRESO, body(type=TxType.income), TxType.income, True)


def test_reembolso_usa_categoria_de_gasto():
    validate(INGRESO, body(type=TxType.income, is_refund=True), TxType.expense, True)


def test_reembolso_con_categoria_de_ingreso_falla():
    with pytest.raises(ClassificationError):
        validate(INGRESO, body(type=TxType.income, is_refund=True), TxType.income, True)


def test_reembolso_en_gasto_falla():
    with pytest.raises(ClassificationError, match="Reembolso"):
        validate(GASTO, body(is_refund=True), TxType.expense, True)


def test_excepcional_en_ingreso_falla():
    with pytest.raises(ClassificationError, match="Excepcional"):
        validate(INGRESO, body(type=TxType.income, is_exceptional=True), TxType.income, True)


def test_movimiento_sin_categoria_vale():
    validate(GASTO, body(type=TxType.transfer, category_id=None), None, False)
    validate(INGRESO, body(type=TxType.transfer, category_id=None), None, False)


def test_movimiento_con_categoria_falla():
    with pytest.raises(ClassificationError):
        validate(GASTO, body(type=TxType.transfer), TxType.expense, True)


def test_movimiento_con_regla_falla():
    with pytest.raises(ClassificationError, match="regla"):
        validate(GASTO, body(type=TxType.transfer, category_id=None, rule={}), None, False)


def test_gasto_sin_categoria_falla():
    with pytest.raises(ClassificationError):
        validate(GASTO, body(category_id=None), None, False)


def test_regla_con_reembolso_falla():
    with pytest.raises(ClassificationError, match="regla"):
        validate(INGRESO, body(type=TxType.income, is_refund=True, rule={}), TxType.expense, True)


def test_categoria_inactiva_falla():
    with pytest.raises(ClassificationError, match="desactivada"):
        validate(GASTO, body(), TxType.expense, False)
