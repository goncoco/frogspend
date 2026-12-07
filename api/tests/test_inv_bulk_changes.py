"""Invariantes de la migración 0005: operaciones en bloque append-only y reglas exactas únicas."""
from decimal import Decimal

from sqlalchemy import text

from app.models import BulkChange, Rule
from tests import factories as f
from tests.dbutil import violates


def _bulk(db):
    b = BulkChange(kind="reapply")
    db.add(b)
    db.flush()
    return b


def _rule(db, value, amount=None):
    r = Rule(priority=10, matcher={"field": "normalized", "op": "iexact", "value": value},
             category_id=f.category(db, "Super").id, amount=amount)
    db.add(r)
    db.flush()
    return r


def test_bulk_change_no_se_edita(db):
    b = _bulk(db)
    with violates(db, "append-only"):
        db.execute(text("UPDATE bulk_changes SET kind = 'undo' WHERE id = :id"), {"id": b.id})


def test_bulk_change_no_se_borra(db):
    b = _bulk(db)
    with violates(db, "append-only"):
        db.execute(text("DELETE FROM bulk_changes WHERE id = :id"), {"id": b.id})


def test_regla_exacta_duplicada_la_rechaza_la_bbdd(db):
    _rule(db, "MERCADONA STA. M")
    with violates(db, "ux_rules_exact"):
        _rule(db, "mercadona sta. m")


def test_misma_regla_con_importe_si_entra(db):
    _rule(db, "APPLE.COM/BILL")
    _rule(db, "APPLE.COM/BILL", Decimal("-2.99"))


def test_importe_cero_no_vale(db):
    with violates(db, "ck_rule_amount"):
        _rule(db, "NETFLIX.COM", Decimal("0"))


def test_evento_con_bulk_id(db):
    from app.models import ClassificationEvent

    t = f.tx(db, "-10.00")
    b = _bulk(db)
    e = ClassificationEvent(transaction_id=t.id, actor="user", after={}, bulk_id=b.id)
    db.add(e)
    db.flush()
    assert e.bulk_id == b.id


# --- Migración 0006: desactivar una categoría es otra operación en bloque ----------------------

def test_bulk_deactivate_admitido(db):
    rule = _rule(db, "NETFLIX.COM")
    b = BulkChange(kind="deactivate", category_id=f.category(db, "Suscripciones").id,
                   target_category_id=f.category(db, "Ocio").id, rule_ids=[rule.id])
    db.add(b)
    db.flush()
    db.refresh(b)
    assert b.rule_ids == [rule.id]


def test_bulk_kind_desconocido_falla(db):
    with violates(db, "ck_bulk_kind"):
        db.add(BulkChange(kind="borrar"))
        db.flush()


def test_entrada_con_bulk_id(db):
    from app.models import PersonEntry, PersonEntryKind

    b = _bulk(db)
    e = f.person_entry(db, f.person(db), PersonEntryKind.paid_for_me, "-5.00", "Ocio")
    e2 = PersonEntry(person_id=e.person_id, kind=e.kind, amount=e.amount, date=e.date, category_id=e.category_id, bulk_id=b.id)
    db.add(e2)
    db.flush()
    assert e2.bulk_id == b.id
