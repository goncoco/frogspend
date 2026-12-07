import pytest

from decimal import Decimal

from app.pipeline.rules_engine import InvalidRuleError, RuleDef, by_specificity, first_match


def _rule(priority, matcher, rule_id=None):
    return RuleDef(id=rule_id or priority, priority=priority, matcher=matcher, category_id="cat")


TX = {"description_raw": "COMPRA TARJ. MERCADONA VALENCIA", "counterparty": None, "title": "Mercadona Valencia"}


def test_icontains_case_insensitive():
    rule = _rule(1, {"field": "description_raw", "op": "icontains", "value": "mercadona"})
    assert first_match([rule], TX) is rule


def test_prioridad_primera_que_matchea_gana():
    r_generica = _rule(10, {"field": "description_raw", "op": "icontains", "value": "COMPRA"})
    r_especifica = _rule(1, {"field": "description_raw", "op": "icontains", "value": "MERCADONA"})
    assert first_match([r_especifica, r_generica], TX) is r_especifica


def test_iexact_y_regex():
    assert first_match([_rule(1, {"field": "title", "op": "iexact", "value": "mercadona valencia"})], TX)
    assert first_match([_rule(1, {"field": "description_raw", "op": "regex", "value": r"MERCADONA\s+VAL"})], TX)


def test_campo_none_no_matchea():
    rule = _rule(1, {"field": "counterparty", "op": "icontains", "value": "juan"})
    assert first_match([rule], TX) is None


def test_matcher_invalido_falla_ruidosamente():
    with pytest.raises(InvalidRuleError):
        first_match([_rule(1, {"field": "sql_injection", "op": "icontains", "value": "x"})], TX)
    with pytest.raises(InvalidRuleError):
        first_match([_rule(1, {"field": "title", "op": "unknown_op", "value": "x"})], TX)
    with pytest.raises(InvalidRuleError):
        first_match([_rule(1, {"field": "title", "op": "regex", "value": "("})], TX)


def test_normalized_matchea():
    rule = _rule(1, {"field": "normalized", "op": "icontains", "value": "mercadona"})
    assert first_match([rule], {"normalized": "MERCADONA AV PORTUGAL"}) is rule


def _exact(priority, value, amount=None, rule_id=None):
    return RuleDef(id=rule_id or value, priority=priority,
                   matcher={"field": "normalized", "op": "iexact", "value": value}, category_id="cat", amount=amount)


def test_iexact_no_casa_con_trozos():
    rule = _exact(1, "BAR PEPE")
    assert first_match([rule], {"normalized": "BAR PEPE", "amount": Decimal("-5")}) is rule
    assert first_match([rule], {"normalized": "BAR PEPE CENTRO", "amount": Decimal("-5")}) is None
    assert first_match([rule], {"normalized": "BARCELONA PARKING", "amount": Decimal("-5")}) is None


def test_gana_la_regla_con_importe():
    general = _exact(10, "APPLE.COM/BILL", rule_id="ocio")
    icloud = _exact(20, "APPLE.COM/BILL", Decimal("-2.99"), rule_id="suscripciones")
    rules = by_specificity([general, icloud])
    assert first_match(rules, {"normalized": "APPLE.COM/BILL", "amount": Decimal("-2.99")}) is icloud
    assert first_match(rules, {"normalized": "APPLE.COM/BILL", "amount": Decimal("-0.99")}) is general
