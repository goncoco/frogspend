"""Menores del 6b-1 que entran en el 6b-2: el signo en el aviso de importe y en Reaplicar, y la
regla repetida desactivada."""
from sqlalchemy import select

from app.models import Category, Rule
from tests import factories as f
from tests.test_reapply import classify, decathlon


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


def test_aviso_de_importe_solo_con_regla_del_mismo_signo(client, db):
    """Apple devuelve 2,99 €: la regla de 2,99 € de gasto no tiene nada que decir de un ingreso."""
    a = f.tx(db, "-2.99", description="APPLE.COM/BILL")
    devolucion = f.tx(db, "2.99", description="APPLE.COM/BILL")
    otro_precio = f.tx(db, "-3.99", description="APPLE.COM/BILL")
    classify(client, db, a, "Suscripciones", rule={"with_amount": True})
    pending = {p["id"]: p for p in client.get("/review/pending").json()}
    assert pending[str(devolucion.id)]["rule_amount_mismatch"] is None
    assert pending[str(otro_precio.id)]["rule_amount_mismatch"] == "2.99"


def test_regla_repetida_desactivada_lo_dice(client, db):
    a = f.tx(db, "-9.99", description="NETFLIX.COM")
    b = f.tx(db, "-9.99", description="NETFLIX.COM")
    rule_id = classify(client, db, a, "Suscripciones", rule={})["rule_id"]
    db.get(Rule, rule_id).active = False
    db.flush()
    res = client.post(f"/transactions/{b.id}/classify",
                      json={"type": "expense", "category_id": str(cat(db, "Suscripciones").id), "rule": {}})
    assert (res.status_code, res.json()["detail"]) == (
        422, "Ya tienes una regla para «NETFLIX.COM», desactivada. Actívala en Ajustes › Reglas.")
    db.get(Rule, rule_id).active = False  # el 422 de la tarjeta hace rollback en la sesión compartida del test
    db.flush()
    res = client.post("/rules", json={"concept": "NETFLIX.COM", "category_id": str(cat(db, "Ocio").id)})
    assert res.json()["detail"] == "Ya tienes una regla para «NETFLIX.COM», desactivada. Actívala en Ajustes › Reglas."


def test_reaplicar_cuenta_aparte_lo_de_signo_contrario(client, db):
    """Un ingreso normal de Decathlon (no una devolución) no es «devolución, Movimiento o pago a persona»."""
    rule_id, _ = decathlon(client, db)
    ingreso = f.tx(db, "50.00", description="DECATHLON MADRID ALCALA")
    classify(client, db, ingreso, "Otros ingresos")
    p = client.get(f"/rules/{rule_id}/reapply").json()
    assert (p["never"], p["other_sign"], p["kind"]) == (1, 1, "expense")
