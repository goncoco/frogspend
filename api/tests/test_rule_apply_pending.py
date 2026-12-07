"""Aplicar una regla recién creada a los pendientes que encajan, solo si el usuario lo pide (pieza C)."""
import uuid

from sqlalchemy import select

from app.models import Category, ClassificationEvent, Rule, TxStatus
from tests import factories as f


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


def classify(client, db, tx, name, **kw):
    res = client.post(f"/transactions/{tx.id}/classify",
                      json={"type": "expense", "category_id": str(cat(db, name).id), **kw})
    assert res.status_code == 200, res.text
    return res.json()


def test_respuesta_de_clasificar_cuenta_coincidencias(client, db):
    a = f.tx(db, "-10.00", description="COMPRA TARJ. MERCADONA STA. M")
    f.tx(db, "-12.00", description="MERCADONA STA. M")
    f.tx(db, "-13.00", description="mercadona  sta. m")
    f.tx(db, "40.00", description="MERCADONA STA. M")  # ingreso: una regla a Super no le aplica
    f.tx(db, "-9.00", description="MERCADONA AV. C")  # otra tienda: otro concepto
    assert classify(client, db, a, "Super", rule={})["rule_matches_pending"] == 2


def test_aplica_solo_a_pendientes(client, db):
    a = f.tx(db, "-10.00", description="MERCADONA STA. M")
    b = f.tx(db, "-12.00", description="MERCADONA STA. M")
    c = f.tx(db, "-13.00", description="MERCADONA STA. M")
    ocio = f.tx(db, "-14.00", description="MERCADONA STA. M")
    classify(client, db, ocio, "Ocio")
    rule_id = classify(client, db, a, "Super", rule={})["rule_id"]

    res = client.post(f"/rules/{rule_id}/apply-pending")
    assert res.status_code == 200, res.text
    assert res.json() == {"applied": 2}
    for t in (b, c):
        db.refresh(t)
        assert (t.status, t.category_id) == (TxStatus.classified, cat(db, "Super").id)
        last = db.scalars(select(ClassificationEvent).where(ClassificationEvent.transaction_id == t.id)
                          .order_by(ClassificationEvent.id.desc())).first()
        assert last.actor == f"rule:{rule_id}"
    db.refresh(ocio)
    assert ocio.category_id == cat(db, "Ocio").id
    rule = db.get(Rule, uuid.UUID(rule_id))
    db.refresh(rule)
    assert rule.hit_count == 2


def test_regla_inactiva_409(client, db):
    a = f.tx(db, "-10.00", description="MERCADONA STA. M")
    rule_id = classify(client, db, a, "Super", rule={})["rule_id"]
    db.get(Rule, uuid.UUID(rule_id)).active = False
    db.flush()
    assert client.post(f"/rules/{rule_id}/apply-pending").status_code == 409


def test_regla_inexistente_404(client):
    assert client.post(f"/rules/{uuid.uuid4()}/apply-pending").status_code == 404


def test_gana_la_regla_con_importe_al_aplicar(client, db):
    a = f.tx(db, "-2.99", description="APPLE.COM/BILL")
    b = f.tx(db, "-0.99", description="APPLE.COM/BILL")
    f.tx(db, "-2.99", description="APPLE.COM/BILL")
    classify(client, db, a, "Suscripciones", rule={"with_amount": True})
    general = classify(client, db, b, "Ocio", rule={})
    assert general["rule_matches_pending"] == 0  # el otro de 2,99 lo gana la regla con importe
