"""Ajustes › Reglas (§6.4): lista, conceptos, encaje, crear y editar. Editar no toca movimientos."""
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.models import Category, Rule
from tests import factories as f


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


def classify(client, db, tx, name, **kw):
    res = client.post(f"/transactions/{tx.id}/classify",
                      json={"type": "expense", "category_id": str(cat(db, name).id), **kw})
    assert res.status_code == 200, res.text
    return res.json()


def test_lista_con_recuento(client, db):
    a = f.tx(db, "-10.00", description="MERCADONA STA. M")
    b = f.tx(db, "-12.00", description="MERCADONA STA. M")
    rule_id = classify(client, db, a, "Super", rule={})["rule_id"]
    assert client.post(f"/rules/{rule_id}/apply-pending").json() == {"applied": 1}
    classify(client, db, b, "Ocio")  # el usuario lo cambia a mano: ya no es de la regla
    rules = client.get("/rules").json()
    assert rules == [{
        "id": rule_id, "concept": "MERCADONA STA. M", "exact": True, "amount": None,
        "category_id": str(cat(db, "Super").id), "category": "Super", "category_look": {"color": "verde", "icon": "super"}, "active": True, "count": 0,
    }]


def test_recuento_cuenta_lo_que_puso_la_regla(client, db):
    a = f.tx(db, "-10.00", description="MERCADONA STA. M")
    f.tx(db, "-12.00", description="MERCADONA STA. M")
    f.tx(db, "-13.00", description="MERCADONA STA. M")
    rule_id = classify(client, db, a, "Super", rule={})["rule_id"]
    client.post(f"/rules/{rule_id}/apply-pending")
    assert client.get("/rules").json()[0]["count"] == 2


def test_lista_ordenada_por_categoria_y_concepto(client, db):
    for desc, name in (("ZZZ", "Super"), ("NETFLIX.COM", "Suscripciones"), ("AAA", "Super")):
        classify(client, db, f.tx(db, "-1.00", description=desc), name, rule={})
    assert [r["concept"] for r in client.get("/rules").json()] == ["AAA", "ZZZ", "NETFLIX.COM"]


def test_conceptos(client, db):
    a = f.tx(db, "-20.00", description="MERCADONA STA. M", booked_at=date(2026, 11, 1))
    f.tx(db, "-20.00", description="mercadona sta. m", booked_at=date(2026, 11, 2))
    f.tx(db, "-35.10", description="COMPRA TARJ. MERCADONA STA. M", booked_at=date(2026, 11, 3))
    f.tx(db, "-2.99", description="APPLE.COM/BILL")
    classify(client, db, a, "Super")
    assert client.get("/rules/concepts", params={"q": "merca"}).json() == [
        {"concept": "MERCADONA STA. M", "count": 3, "amount": "20.00", "kind": "expense", "last_category": "Super", "last_category_look": {"color": "verde", "icon": "super"},
         "has_rule": False},
    ]


def test_conceptos_marca_los_que_tienen_regla(client, db):
    a = f.tx(db, "-2.99", description="APPLE.COM/BILL")
    classify(client, db, a, "Suscripciones", rule={"with_amount": True})
    [row] = client.get("/rules/concepts", params={"q": "apple"}).json()
    assert row["has_rule"] is True


def test_fits(client, db):
    for amount in ("-2.99", "-2.99", "-2.99", "-0.99"):
        f.tx(db, amount, description="APPLE.COM/BILL")
    f.tx(db, "2.99", description="APPLE.COM/BILL")  # una devolución: otro signo
    subs = str(cat(db, "Suscripciones").id)
    params = {"concept": "APPLE.COM/BILL", "category_id": subs}
    assert client.get("/rules/fits", params={**params, "amount": "2.99"}).json() == {"count": 3}
    assert client.get("/rules/fits", params=params).json() == {"count": 4}


def test_crear_editar_y_duplicado(client, db):
    t = f.tx(db, "-2.99", description="APPLE.COM/BILL")
    subs = str(cat(db, "Suscripciones").id)
    body = {"concept": "APPLE.COM/BILL", "amount": "2.99", "category_id": subs}
    res = client.post("/rules", json=body)
    assert res.status_code == 200, res.text
    rule = db.get(Rule, uuid.UUID(res.json()["id"]))
    assert rule.amount == Decimal("-2.99")
    assert rule.matcher == {"field": "normalized", "op": "iexact", "value": "APPLE.COM/BILL"}

    dup = client.post("/rules", json=body)
    assert dup.status_code == 422
    assert dup.json()["detail"] == "Ya tienes una regla para «APPLE.COM/BILL» de 2,99 €"

    classify(client, db, t, "Suscripciones")
    res = client.patch(f"/rules/{rule.id}", json={"category_id": str(cat(db, "Ocio").id)})
    assert res.status_code == 200, res.text
    db.refresh(t)
    assert t.category_id == cat(db, "Suscripciones").id  # editar solo vale para lo que entre


def test_patch_a_duplicado_422(client, db):
    f.tx(db, "-2.99", description="APPLE.COM/BILL")
    subs = str(cat(db, "Suscripciones").id)
    client.post("/rules", json={"concept": "APPLE.COM/BILL", "amount": None, "category_id": subs})
    other = client.post("/rules", json={"concept": "APPLE.COM/BILL", "amount": "2.99", "category_id": subs}).json()["id"]
    res = client.patch(f"/rules/{other}", json={"amount": None})
    assert res.status_code == 422
    assert res.json()["detail"] == "Ya tienes una regla para «APPLE.COM/BILL»"


def test_patch_desactiva(client, db):
    f.tx(db, "-1.00", description="NETFLIX.COM")
    rid = client.post("/rules", json={"concept": "NETFLIX.COM", "amount": None,
                                      "category_id": str(cat(db, "Suscripciones").id)}).json()["id"]
    assert client.patch(f"/rules/{rid}", json={"active": False}).status_code == 200
    assert client.get("/rules").json()[0]["active"] is False


def test_concepto_inexistente(client, db):
    res = client.post("/rules", json={"concept": "NADA ASI", "amount": None, "category_id": str(cat(db, "Super").id)})
    assert res.status_code == 422
    assert res.json()["detail"] == "Ningún movimiento tiene ese concepto"


def test_categoria_desactivada_422(client, db):
    f.tx(db, "-1.00", description="X")
    otros = cat(db, "Otros")
    otros.active = False
    db.flush()
    res = client.post("/rules", json={"concept": "X", "amount": None, "category_id": str(otros.id)})
    assert res.status_code == 422
    assert res.json()["detail"] == "Esa categoría está desactivada"


def test_importe_invalido(client, db):
    f.tx(db, "-1.00", description="X")
    super_ = str(cat(db, "Super").id)
    for amount in ("0", "-3", "1.234"):
        res = client.post("/rules", json={"concept": "X", "amount": amount, "category_id": super_})
        assert res.status_code == 422, amount
        assert res.json()["detail"] == "El importe va en positivo, con céntimos como mucho"


def test_regla_inexistente_404(client):
    assert client.patch(f"/rules/{uuid.uuid4()}", json={"active": False}).status_code == 404


def test_concepto_que_empieza_por_prefijo(client, db):
    # «COMPRA TARJ. COMPRA GAMER SL» se limpia a «COMPRA GAMER SL»: no hay que volver a limpiarlo
    f.tx(db, "-9.00", description="COMPRA TARJ. COMPRA GAMER SL")
    [row] = client.get("/rules/concepts", params={"q": "gamer"}).json()
    assert row["concept"] == "COMPRA GAMER SL"
    super_ = str(cat(db, "Super").id)
    assert client.get("/rules/fits", params={"concept": row["concept"], "category_id": super_}).json() == {"count": 1}
    res = client.post("/rules", json={"concept": row["concept"], "amount": None, "category_id": super_})
    assert res.status_code == 200, res.text


def test_desactivar_con_la_categoria_desactivada(client, db):
    f.tx(db, "-1.00", description="NETFLIX.COM")
    subs = cat(db, "Suscripciones")
    rid = client.post("/rules", json={"concept": "NETFLIX.COM", "amount": None, "category_id": str(subs.id)}).json()["id"]
    subs.active = False
    db.flush()
    # La hoja manda todos los campos aunque solo cambie «Activa»
    res = client.patch(f"/rules/{rid}", json={"concept": "NETFLIX.COM", "amount": None, "category_id": str(subs.id), "active": False})
    assert res.status_code == 200, res.text


def test_desactivar_una_regla_contiene_antigua(client, db):
    old = Rule(priority=10, matcher={"field": "normalized", "op": "icontains", "value": "mercadona"},
               category_id=cat(db, "Super").id)
    db.add(old)
    db.flush()
    res = client.patch(f"/rules/{old.id}", json={"concept": "mercadona", "amount": None,
                                                 "category_id": str(cat(db, "Super").id), "active": False})
    assert res.status_code == 200, res.text
    db.refresh(old)
    assert old.matcher["op"] == "icontains" and old.active is False
