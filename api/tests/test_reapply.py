"""Reaplicar una regla a lo ya clasificado (variante A, §6.4) y Deshacer en bloque."""
from sqlalchemy import select

from app.models import Allocation, Category, ClassificationEvent
from tests import factories as f

DEC = "DECATHLON MADRID ALCALA"


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


def classify(client, db, tx, name, **kw):
    body = {"type": "expense" if tx.amount_eur < 0 else "income", "category_id": str(cat(db, name).id), **kw}
    res = client.post(f"/transactions/{tx.id}/classify", json=body)
    assert res.status_code == 200, res.text
    return res.json()


def last_event(db, tx):
    return db.scalars(select(ClassificationEvent).where(ClassificationEvent.transaction_id == tx.id)
                      .order_by(ClassificationEvent.id.desc())).first()


def decathlon(client, db):
    """a, a mano con la regla; b, c y d, por la regla; e a mano en Regalos; g ya en Ocio;
    h, una devolución. Luego la regla pasa de Compras a Ocio."""
    t = {k: f.tx(db, amount, description=DEC) for k, amount in
         (("a", "-34.99"), ("b", "-21.99"), ("c", "-59.90"), ("d", "-45.00"), ("e", "-39.99"), ("g", "-18.00"), ("h", "25.00"))}
    classify(client, db, t["e"], "Regalos")
    classify(client, db, t["g"], "Ocio")
    classify(client, db, t["h"], "Compras", is_refund=True)
    rule_id = classify(client, db, t["a"], "Compras", rule={})["rule_id"]
    assert client.post(f"/rules/{rule_id}/apply-pending").json() == {"applied": 3}
    assert client.patch(f"/rules/{rule_id}", json={"category_id": str(cat(db, "Ocio").id)}).status_code == 200
    return rule_id, t


def test_grupos(client, db):
    rule_id, _ = decathlon(client, db)
    p = client.get(f"/rules/{rule_id}/reapply").json()
    assert p["by_rule"] == 3
    assert p["by_category"] == [{"category": "Compras", "count": 3}]
    assert sorted(m["category"] for m in p["manual"]) == ["Compras", "Regalos"]
    assert (p["never"], p["same"], p["other"]) == (1, 1, 0)


def test_otra_regla_gana(client, db):
    rule_id, t = decathlon(client, db)
    res = client.post("/rules", json={"concept": DEC, "amount": "59.90", "category_id": str(cat(db, "Salud").id)})
    assert res.status_code == 200, res.text
    p = client.get(f"/rules/{rule_id}/reapply").json()
    assert (p["by_rule"], p["other"]) == (2, 1)
    client.post(f"/rules/{rule_id}/reapply", json={"include_manual": False})
    db.refresh(t["c"])
    assert t["c"].category_id == cat(db, "Compras").id


def test_aplicar_solo_categoria(client, db):
    ana = f.person(db, "Ana")
    split = f.tx(db, "-80.00", description=DEC)
    classify(client, db, split, "Compras", is_exceptional=True,
             allocations=[{"kind": "owed", "amount": "30.00", "person_id": str(ana.id)}])
    rule_id, _ = decathlon(client, db)
    before = sorted((a.kind.value, str(a.amount)) for a in db.scalars(select(Allocation).where(Allocation.transaction_id == split.id)))
    res = client.post(f"/rules/{rule_id}/reapply", json={"include_manual": True})
    assert res.status_code == 200, res.text
    db.refresh(split)
    assert split.category_id == cat(db, "Ocio").id
    assert split.is_exceptional is True
    after = sorted((a.kind.value, str(a.amount)) for a in db.scalars(select(Allocation).where(Allocation.transaction_id == split.id)))
    assert after == before
    ev = last_event(db, split)
    assert ev.actor == f"rule:{rule_id}"
    assert str(ev.bulk_id) == res.json()["bulk_id"]


def test_incluir_a_mano(client, db):
    rule_id, _ = decathlon(client, db)
    res = client.post(f"/rules/{rule_id}/reapply", json={"include_manual": True})
    assert res.json()["changed"] == 5


def test_solo_lo_de_la_regla_por_defecto(client, db):
    rule_id, t = decathlon(client, db)
    assert client.post(f"/rules/{rule_id}/reapply", json={"include_manual": False}).json()["changed"] == 3
    for k in "bcd":
        db.refresh(t[k])
        assert t[k].category_id == cat(db, "Ocio").id
    for k, name in (("a", "Compras"), ("e", "Regalos"), ("h", "Compras")):
        db.refresh(t[k])
        assert t[k].category_id == cat(db, name).id


def test_deshacer_en_bloque_respeta_cambios_despues(client, db):
    rule_id, t = decathlon(client, db)
    bulk = client.post(f"/rules/{rule_id}/reapply", json={"include_manual": False}).json()["bulk_id"]
    classify(client, db, t["b"], "Super")
    res = client.post(f"/bulk-changes/{bulk}/undo")
    assert res.status_code == 200, res.text
    assert res.json() == {"undone": 2, "skipped": 1}
    db.refresh(t["b"])
    assert t["b"].category_id == cat(db, "Super").id
    for k in "cd":
        db.refresh(t[k])
        assert t[k].category_id == cat(db, "Compras").id
        ev = last_event(db, t[k])
        assert (ev.actor, ev.reverts_event_id is not None, ev.bulk_id is not None) == ("user", True, True)
    assert client.post(f"/bulk-changes/{bulk}/undo").status_code == 409


def test_nada_que_cambiar_409(client, db):
    rule_id, _ = decathlon(client, db)
    client.post(f"/rules/{rule_id}/reapply", json={"include_manual": True})
    assert client.post(f"/rules/{rule_id}/reapply", json={"include_manual": True}).status_code == 409


def test_regla_desactivada_409(client, db):
    rule_id, _ = decathlon(client, db)
    client.patch(f"/rules/{rule_id}", json={"active": False})
    assert client.post(f"/rules/{rule_id}/reapply", json={"include_manual": False}).status_code == 409


def test_motivo_y_hora_del_origen(client, db):
    rule_id, t = decathlon(client, db)
    bulk = client.post(f"/rules/{rule_id}/reapply", json={"include_manual": False}).json()["bulk_id"]
    reapplied = last_event(db, t["c"])
    d = client.get(f"/transactions/{t['c'].id}/detail").json()
    assert d["events"][0]["reason"] == "reapply"
    assert d["tx"]["origin"]["at"] == reapplied.at.isoformat()

    classify(client, db, t["c"], "Super")
    assert client.post(f"/transactions/{t['c'].id}/undo").status_code == 200
    d = client.get(f"/transactions/{t['c'].id}/detail").json()
    assert d["tx"]["origin"]["actor"] == "rule"
    assert d["tx"]["origin"]["at"] == reapplied.at.isoformat()  # no la hora del deshacer

    client.post(f"/bulk-changes/{bulk}/undo")
    d = client.get(f"/transactions/{t['d'].id}/detail").json()
    assert d["events"][0]["reason"] == "undo_bulk"
