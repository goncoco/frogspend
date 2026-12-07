"""Deshacer en bloque la desactivación de una categoría (paso 6b-2).

Vuelve todo como estaba con eventos y entradas nuevas, sin pisar lo que el usuario cambió después.
"""
from sqlalchemy import func, select

from app.domain import balances
from app.models import BulkChange, Category, PersonEntry, Rule, Transaction
from tests import factories
from tests.test_categories_deactivate import cat, deactivate, figures, hoy, subs  # noqa: F401 (fixtures)

PERIODS = [("total",), ("month", "2026-10-15"), ("month", "2026-11-10")]


def state(client, db, person):
    return {
        "txs": sorted((str(t.amount_eur), t.category_id) for t in db.scalars(select(Transaction))),
        "rules": sorted(str(r.category_id) for r in db.scalars(select(Rule))),
        "balance": balances.balance(db, person.id),
        "home": [figures(client, *p) for p in PERIODS],
    }


def undo(client, bulk_id):
    return client.post(f"/bulk-changes/{bulk_id}/undo")


def test_deshacer_lo_deja_todo_como_estaba(client, db, subs):
    before = state(client, db, subs)
    res = deactivate(client, cat(db, "Suscripciones"), cat(db, "Ocio"))
    r = undo(client, res.json()["bulk_id"])
    assert r.status_code == 200, r.text
    assert r.json() == {"undone": 4, "skipped": 0}
    assert cat(db, "Suscripciones").active
    assert state(client, db, subs) == before


def test_no_pisa_un_movimiento_cambiado_despues(client, db, subs):
    res = deactivate(client, cat(db, "Suscripciones"), cat(db, "Ocio"))
    t = db.scalar(select(Transaction).where(Transaction.amount_eur == -120))
    body = {"type": "expense", "category_id": str(cat(db, "Compras").id), "is_exceptional": True}
    assert client.post(f"/transactions/{t.id}/classify", json=body).status_code == 200
    assert undo(client, res.json()["bulk_id"]).json() == {"undone": 3, "skipped": 1}
    assert t.category_id == cat(db, "Compras").id


def test_no_rehace_una_copia_que_deshiciste_en_la_ficha(client, db, subs):
    res = deactivate(client, cat(db, "Suscripciones"), cat(db, "Ocio"))
    bulk_id = res.json()["bulk_id"]
    copy = db.scalar(select(PersonEntry).where(PersonEntry.bulk_id == bulk_id, PersonEntry.reverts_entry_id.is_(None),
                                               PersonEntry.amount == -15))
    assert client.post(f"/person-entries/{copy.id}/undo").status_code == 200
    saldo = balances.balance(db, subs.id)
    assert undo(client, bulk_id).json() == {"undone": 4, "skipped": 1}
    assert balances.balance(db, subs.id) == saldo


def test_con_12_activas_otra_vez_da_409_y_no_cambia_nada(client, db, subs):
    res = deactivate(client, cat(db, "Suscripciones"), cat(db, "Ocio"))
    assert client.post("/categories", json={"name": "Mascotas", "kind": "expense"}).status_code == 200
    r = undo(client, res.json()["bulk_id"])
    assert (r.status_code, r.json()["detail"]) == (
        409, "Para deshacerlo, Suscripciones tiene que volver y ya tienes 12 de gasto. Desactiva otra antes.")
    assert not cat(db, "Suscripciones").active
    assert db.scalar(select(func.count()).select_from(BulkChange).where(BulkChange.kind == "undo")) == 0


def test_deshacer_dos_veces_409(client, db, subs):
    bulk_id = deactivate(client, cat(db, "Suscripciones"), cat(db, "Ocio")).json()["bulk_id"]
    assert undo(client, bulk_id).status_code == 200
    assert undo(client, bulk_id).status_code == 409


def test_deshacer_una_sin_uso_la_reactiva(client, db):
    bulk_id = deactivate(client, cat(db, "Regalos")).json()["bulk_id"]
    assert undo(client, bulk_id).json() == {"undone": 0, "skipped": 0}
    assert cat(db, "Regalos").active


def test_la_ficha_dice_al_desactivar_que(client, db, subs):
    deactivate(client, cat(db, "Suscripciones"), cat(db, "Ocio"))
    db.scalar(select(Category).where(Category.key == "suscripciones")).name = "Subs"
    db.flush()
    t = db.scalar(select(Transaction).where(Transaction.amount_eur == -120))
    [last, *_] = client.get(f"/transactions/{t.id}/detail").json()["events"]
    assert (last["reason"], last["reason_category"]) == ("deactivate", "Subs")


def test_deshacer_de_clasificar_no_deshace_una_desactivacion(client, db):
    """«Deshacer el último» de Clasificar es para lo que clasificó el usuario, no para una operación en bloque."""
    t = factories.tx(db, "-9.99", description="NETFLIX.COM")
    body = {"type": "expense", "category_id": str(cat(db, "Suscripciones").id)}
    assert client.post(f"/transactions/{t.id}/classify", json=body).status_code == 200
    deactivate(client, cat(db, "Suscripciones"), cat(db, "Ocio"))
    res = client.post(f"/transactions/{t.id}/undo")
    assert res.status_code == 409
    assert t.category_id == cat(db, "Ocio").id


def test_lo_que_puso_una_regla_sigue_siendo_de_la_regla_tras_desactivar(client, db):
    """La regla pasa al destino con sus movimientos: los sigue contando y Reaplicar los ve como suyos."""
    a, b = factories.tx(db, "-9.99", description="NETFLIX.COM"), factories.tx(db, "-9.99", description="NETFLIX.COM")
    body = {"type": "expense", "category_id": str(cat(db, "Suscripciones").id), "rule": {}}
    rule_id = client.post(f"/transactions/{a.id}/classify", json=body).json()["rule_id"]
    assert client.post(f"/rules/{rule_id}/apply-pending").json() == {"applied": 1}
    deactivate(client, cat(db, "Suscripciones"), cat(db, "Ocio"))
    [rule] = client.get("/rules").json()
    assert (rule["category"], rule["count"]) == ("Ocio", 1)
    detail = client.get(f"/transactions/{b.id}/detail").json()
    assert detail["tx"]["origin"]["actor"] == "rule"
    assert detail["events"][0]["reason"] == "deactivate"
