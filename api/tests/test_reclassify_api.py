"""Reclasificar desde el Historial: es POST /classify sobre algo ya clasificado (§6.5)."""
from decimal import Decimal

from sqlalchemy import select

from app.models import Allocation, Category, ClassificationEvent, TxStatus
from tests import factories as f


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


def post(client, t, **body):
    return client.post(f"/transactions/{t.id}/classify", json={"type": "expense", **body})


def test_reclasificar_conserva_division(client, db):
    ana, juan = f.person(db, "Ana"), f.person(db, "Juan")
    t = f.tx(db, "-80.00")
    split = [
        {"kind": "invited", "amount": "20.00", "person_id": str(ana.id)},
        {"kind": "owed", "amount": "20.00", "person_id": str(juan.id)},
    ]
    assert post(client, t, category_id=str(cat(db, "Comer fuera").id), allocations=split).status_code == 200
    res = post(client, t, category_id=str(cat(db, "Ocio").id), allocations=split)
    assert res.status_code == 200, res.text
    db.refresh(t)
    assert t.category_id == cat(db, "Ocio").id
    allocs = db.scalars(select(Allocation).where(Allocation.transaction_id == t.id)).all()
    assert sum(a.amount for a in allocs) == Decimal("-80.00")
    assert sorted((a.kind.value, a.amount) for a in allocs if a.person_id) == [
        ("invited", Decimal("-20.00")), ("owed", Decimal("-20.00"))]
    last = db.scalars(select(ClassificationEvent).where(ClassificationEvent.transaction_id == t.id)
                      .order_by(ClassificationEvent.id.desc())).first()
    assert last.actor == "user"
    assert last.before["category_id"] == str(cat(db, "Comer fuera").id)


def test_reclasificar_y_deshacer(client, db):
    t = f.tx(db, "-15.00")
    assert post(client, t, category_id=str(cat(db, "Super").id)).status_code == 200
    assert post(client, t, category_id=str(cat(db, "Compras").id)).status_code == 200
    assert client.post(f"/transactions/{t.id}/undo").status_code == 200
    db.refresh(t)
    assert t.category_id == cat(db, "Super").id
    assert t.status == TxStatus.classified
    last = db.scalars(select(ClassificationEvent).where(ClassificationEvent.transaction_id == t.id)
                      .order_by(ClassificationEvent.id.desc())).first()
    assert last.reverts_event_id is not None


def test_reclasificar_movimiento_dividido_422(client, db):
    ana = f.person(db, "Ana")
    t = f.tx(db, "-80.00")
    res = post(client, t, type="transfer", category_id=None,
               allocations=[{"kind": "owed", "amount": "20.00", "person_id": str(ana.id)}])
    assert res.status_code == 422
    assert res.json()["detail"] == "Un Movimiento no se reparte con personas"
