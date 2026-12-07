"""POST /transactions/{id}/classify: cada cambio deja su evento (regla 6)."""
import uuid
from decimal import Decimal

from sqlalchemy import func, select

from app.models import Allocation, AllocationKind, Category, ClassificationEvent, Rule, TxStatus, TxType
from tests import factories as f


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


def events(db, tx):
    return db.scalars(
        select(ClassificationEvent).where(ClassificationEvent.transaction_id == tx.id).order_by(ClassificationEvent.id)
    ).all()


def classify(client, tx, **body):
    return client.post(f"/transactions/{tx.id}/classify", json={"type": "expense", **body})


def test_clasificar_deja_evento_user(client, db):
    t = f.tx(db, "-80.00")
    comer = cat(db, "Comer fuera")
    res = classify(client, t, category_id=str(comer.id))
    assert res.status_code == 200, res.text
    db.refresh(t)
    assert t.status == TxStatus.classified
    assert t.category_id == comer.id
    ev = events(db, t)[-1]
    assert ev.actor == "user"
    assert ev.before["status"] == "pending"
    assert ev.after["category_id"] == str(comer.id)
    assert res.json() == {
        "event_id": ev.id, "rule_id": None, "rule_matches_pending": 0, "alias_learned": None, "persons_created": [],
    }
    allocs = db.scalars(select(Allocation).where(Allocation.transaction_id == t.id)).all()
    assert [(a.kind, a.amount) for a in allocs] == [(AllocationKind.mine, Decimal("-80.00"))]


def test_reclasificar_deja_otro_evento(client, db):
    t = f.tx(db, "-80.00")
    classify(client, t, category_id=str(cat(db, "Super").id))
    classify(client, t, category_id=str(cat(db, "Ocio").id), is_exceptional=True)
    evs = [e for e in events(db, t) if e.actor == "user"]
    assert len(evs) == 2
    assert evs[1].before == evs[0].after
    assert evs[1].after["is_exceptional"] is True


def test_movimiento_quita_categoria(client, db):
    t = f.tx(db, "-300.00")
    classify(client, t, category_id=str(cat(db, "Super").id))
    res = classify(client, t, type="transfer", category_id=None)
    assert res.status_code == 200, res.text
    db.refresh(t)
    assert t.type == TxType.transfer
    assert t.category_id is None


def test_reembolso_con_categoria_de_gasto(client, db):
    t = f.tx(db, "25.00")
    res = client.post(
        f"/transactions/{t.id}/classify",
        json={"type": "income", "category_id": str(cat(db, "Viajes").id), "is_refund": True},
    )
    assert res.status_code == 200, res.text
    db.refresh(t)
    assert t.is_refund is True


def test_regla_desde_tarjeta(client, db):
    t = f.tx(db, "-80.00", description="COMPRA TARJ. BAR LA  esquina")
    db.add(Rule(priority=40, matcher={"field": "title", "op": "icontains", "value": "x"}, category_id=cat(db, "Ocio").id))
    db.flush()
    comer = cat(db, "Comer fuera")
    res = classify(client, t, category_id=str(comer.id), rule={})
    assert res.status_code == 200, res.text
    rule = db.get(Rule, uuid.UUID(res.json()["rule_id"]))
    assert rule.matcher == {"field": "normalized", "op": "iexact", "value": "BAR LA ESQUINA"}
    assert rule.amount is None
    assert rule.category_id == comer.id
    assert rule.created_from == t.id
    assert rule.created_event_id == res.json()["event_id"]
    assert rule.priority == 50
    assert rule.active


def test_validacion_da_422(client, db):
    t = f.tx(db, "-80.00")
    before = len(events(db, t))
    res = classify(client, t, category_id=str(cat(db, "Nómina").id))
    assert res.status_code == 422
    assert "gasto" in res.json()["detail"]
    assert len(events(db, t)) == before


def test_categoria_inexistente_422(client, db):
    t = f.tx(db, "-80.00")
    res = classify(client, t, category_id=str(uuid.uuid4()))
    assert res.status_code == 422


def test_movimiento_inexistente_404(client):
    res = client.post(f"/transactions/{uuid.uuid4()}/classify", json={"type": "transfer"})
    assert res.status_code == 404


def test_categorias_traen_id(client, db):
    res = client.get("/categories")
    first = res.json()[0]
    assert first == {"id": str(cat(db, "Super").id), "key": "super", "name": "Super", "kind": "expense", "position": 1, "color": "verde", "icon": "super"}
    assert db.scalar(select(func.count()).select_from(Category).where(Category.active)) == len(res.json())


def test_regla_con_importe(client, db):
    t = f.tx(db, "-34.27", description="MERCADONA STA. M")
    res = classify(client, t, category_id=str(cat(db, "Super").id), rule={"with_amount": True})
    assert res.status_code == 200, res.text
    assert db.get(Rule, uuid.UUID(res.json()["rule_id"])).amount == Decimal("-34.27")


def test_regla_duplicada_no_clasifica(client, db):
    a = f.tx(db, "-34.27", description="MERCADONA STA. M")
    b = f.tx(db, "-12.00", description="mercadona sta. m")
    assert classify(client, a, category_id=str(cat(db, "Super").id), rule={}).status_code == 200
    before = len(events(db, b))
    res = classify(client, b, category_id=str(cat(db, "Super").id), rule={})
    assert res.status_code == 422
    assert res.json()["detail"] == "Ya tienes una regla para «MERCADONA STA. M»"
    db.refresh(b)
    assert b.status == TxStatus.pending
    assert len(events(db, b)) == before


def test_regla_duplicada_con_importe(client, db):
    a = f.tx(db, "-2.99", description="APPLE.COM/BILL")
    b = f.tx(db, "-2.99", description="APPLE.COM/BILL")
    subs = str(cat(db, "Suscripciones").id)
    assert classify(client, a, category_id=subs, rule={"with_amount": True}).status_code == 200
    res = classify(client, b, category_id=subs, rule={"with_amount": True})
    assert res.json()["detail"] == "Ya tienes una regla para «APPLE.COM/BILL» de 2,99 €"
