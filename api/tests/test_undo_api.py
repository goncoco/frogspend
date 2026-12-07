"""POST /transactions/{id}/undo: deshacer es un evento nuevo, nunca un borrado (regla 6)."""
import uuid

from sqlalchemy import select

from app.models import Category, ClassificationEvent, Rule, TxStatus
from tests import factories as f


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


def events(db, tx):
    return db.scalars(
        select(ClassificationEvent).where(ClassificationEvent.transaction_id == tx.id).order_by(ClassificationEvent.id)
    ).all()


def classify(client, db, tx, name, **kw):
    res = client.post(
        f"/transactions/{tx.id}/classify", json={"type": "expense", "category_id": str(cat(db, name).id), **kw}
    )
    assert res.status_code == 200, res.text
    return res.json()


def import_event(db, tx):
    db.add(ClassificationEvent(transaction_id=tx.id, actor="import", before=None, after={"status": "pending"}))
    db.flush()


def test_deshacer_vuelve_a_pendiente(client, db):
    t = f.tx(db, "-80.00")
    import_event(db, t)
    done = classify(client, db, t, "Comer fuera")
    res = client.post(f"/transactions/{t.id}/undo")
    assert res.status_code == 200, res.text
    db.refresh(t)
    assert t.status == TxStatus.pending
    assert t.category_id is None
    evs = events(db, t)
    assert len(evs) == 3
    assert evs[-1].actor == "user"
    assert evs[-1].reverts_event_id == done["event_id"]
    assert res.json() == {"event_id": evs[-1].id}


def test_deshacer_dos_veces_409(client, db):
    t = f.tx(db, "-80.00")
    classify(client, db, t, "Super")
    assert client.post(f"/transactions/{t.id}/undo").status_code == 200
    res = client.post(f"/transactions/{t.id}/undo")
    assert res.status_code == 409
    assert res.json()["detail"] == "No hay nada que deshacer en este movimiento"


def test_deshacer_sin_eventos_de_gon_409(client, db):
    t = f.tx(db, "-80.00")
    import_event(db, t)
    assert client.post(f"/transactions/{t.id}/undo").status_code == 409


def test_deshacer_tras_regla_409(client, db):
    t = f.tx(db, "-80.00")
    classify(client, db, t, "Super")
    db.add(ClassificationEvent(transaction_id=t.id, actor=f"rule:{uuid.uuid4()}", before={}, after={}))
    db.flush()
    assert client.post(f"/transactions/{t.id}/undo").status_code == 409


def test_deshacer_reclasificacion_vuelve_a_la_anterior(client, db):
    t = f.tx(db, "-80.00")
    classify(client, db, t, "Super")
    classify(client, db, t, "Ocio", is_exceptional=True)
    assert client.post(f"/transactions/{t.id}/undo").status_code == 200
    db.refresh(t)
    assert t.category_id == cat(db, "Super").id
    assert t.is_exceptional is False
    assert t.status == TxStatus.classified


def test_deshacer_borra_regla_sin_uso(client, db):
    t = f.tx(db, "-80.00")
    rule_id = uuid.UUID(classify(client, db, t, "Ocio", rule={})["rule_id"])
    assert client.post(f"/transactions/{t.id}/undo").status_code == 200
    db.expire_all()
    assert db.get(Rule, rule_id) is None


def test_deshacer_desactiva_regla_usada(client, db):
    t = f.tx(db, "-80.00")
    rule_id = uuid.UUID(classify(client, db, t, "Ocio", rule={})["rule_id"])
    db.get(Rule, rule_id).hit_count = 1
    db.flush()
    assert client.post(f"/transactions/{t.id}/undo").status_code == 200
    db.expire_all()
    rule = db.get(Rule, rule_id)
    assert rule is not None and rule.active is False


def test_deshacer_movimiento_inexistente_404(client):
    assert client.post(f"/transactions/{uuid.uuid4()}/undo").status_code == 404
