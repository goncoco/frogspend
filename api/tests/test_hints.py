"""La pista de la tarjeta (§6.3): N veces aquí y la última categoría. Sin BBDD."""
from datetime import date

from app.domain.hints import HintRow, compute_hints, hint_key
from app.models import TxType

SUPER, OCIO = "super", "ocio"


def row(id, key="MERCADONA", day=1, seq=0, classified=False, type=TxType.expense, cat=None, refund=False):
    return HintRow(id=id, key=key, booked_at=date(2026, 1, day), seq=seq, classified=classified,
                   type=type, category_id=cat, is_refund=refund)


def test_sin_gemelos_seen_0():
    target = row("t")
    hint = compute_hints([target], [target])["t"]
    assert hint.seen == 0
    assert hint.last_type is None


def test_cuenta_gemelos_pendientes_y_clasificados():
    rows = [row("a"), row("b"), row("c", classified=True, cat=SUPER), row("t"), row("x", key="OTRO")]
    assert compute_hints([rows[3]], rows)["t"].seen == 3


def test_ultima_es_la_mas_reciente_clasificada():
    rows = [row("a", day=1, classified=True, cat=SUPER), row("b", day=5, classified=True, cat=OCIO),
            row("c", day=9), row("t", day=10)]
    hint = compute_hints([rows[3]], rows)["t"]
    assert hint.last_category_id == OCIO
    assert hint.last_type == TxType.expense


def test_desempate_por_seq():
    rows = [row("a", day=5, seq=2, classified=True, cat=OCIO), row("b", day=5, seq=1, classified=True, cat=SUPER),
            row("t", day=6)]
    assert compute_hints([rows[2]], rows)["t"].last_category_id == OCIO


def test_ultima_movimiento():
    rows = [row("a", classified=True, type=TxType.transfer), row("t")]
    hint = compute_hints([rows[1]], rows)["t"]
    assert hint.last_type == TxType.transfer
    assert hint.last_category_id is None


def test_ultima_reembolso():
    rows = [row("a", classified=True, type=TxType.income, cat=SUPER, refund=True), row("t", type=TxType.income)]
    assert compute_hints([rows[1]], rows)["t"].last_is_refund is True


def test_clave_ignora_mayusculas_y_prefijo():
    assert hint_key("COMPRA TARJ. MERCADONA") == hint_key("compra  mercadona") == "MERCADONA"
