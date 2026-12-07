"""GET /review/pending trae lo que pinta la tarjeta: cuenta y pista."""
from datetime import date

from sqlalchemy import select

from app.models import Category
from tests import factories as f


def test_pending_trae_cuenta_y_pista(client, db):
    acc = f.account(db, "revolut-test")
    old = f.tx(db, "-20.00", acc, description="BAR LA ESQUINA", booked_at=date(2026, 11, 1))
    new = f.tx(db, "-80.00", acc, description="bar la esquina", booked_at=date(2026, 11, 10))
    comer = db.scalar(select(Category).where(Category.name == "Comer fuera"))
    res = client.post(f"/transactions/{old.id}/classify", json={"type": "expense", "category_id": str(comer.id)})
    assert res.status_code == 200

    pending = {p["id"]: p for p in client.get("/review/pending").json()}
    assert str(old.id) not in pending
    item = pending[str(new.id)]
    assert item["account"] == "revolut-test"
    assert item["hint"] == {"seen": 1, "last_type": "expense", "last_category_id": str(comer.id), "last_is_refund": False}


def test_pending_trae_fecha_de_pago_y_ordena_por_ella(client, db):
    acc = f.account(db, "revolut-pago")
    late = f.tx(db, "-9.00", acc, description="PAGADO EL 2", booked_at=date(2026, 1, 2))
    early = f.tx(db, "-8.00", acc, description="PAGADO EL 31", booked_at=date(2026, 1, 3))
    early.paid_on = date(2025, 12, 31)
    db.flush()
    items = [p for p in client.get("/review/pending").json() if p["id"] in (str(late.id), str(early.id))]
    assert [i["id"] for i in items] == [str(early.id), str(late.id)]
    assert items[0]["paid_on"] == "2025-12-31" and items[1]["paid_on"] is None


def test_pending_sin_gemelos_sin_pista(client, db):
    t = f.tx(db, "-5.00", description="COMERCIO UNICO 9F2")
    item = next(p for p in client.get("/review/pending").json() if p["id"] == str(t.id))
    assert item["hint"] is None


def test_pendiente_person_like_y_pista(client, db):
    from app.models import PersonAlias

    juan = f.person(db, "Juan")
    db.add(PersonAlias(person_id=juan.id, alias="Juan García", alias_norm="juan garcia"))
    bizum = f.tx(db, "20.00", description="BIZUM DE JUAN GARCIA LOPEZ")
    bizum.counterparty = "Juan Garcia Lopez"
    sin_nombre = f.tx(db, "24.00", description="BIZUM RECIBIDO")
    super_ = f.tx(db, "-10.50", description="MERCADONA STA. M")
    db.flush()
    pending = {p["id"]: p for p in client.get("/review/pending").json()}
    assert (pending[str(bizum.id)]["person_like"], pending[str(bizum.id)]["person_hint"]) == (True, str(juan.id))
    assert (pending[str(sin_nombre.id)]["person_like"], pending[str(sin_nombre.id)]["person_hint"]) == (True, None)
    assert (pending[str(super_.id)]["person_like"], pending[str(super_.id)]["person_hint"]) == (False, None)


def test_traspaso_emparejado_no_es_de_persona(client, db):
    import uuid

    t = f.tx(db, "-300.00", description="TRANSFERENCIA A REVOLUT")
    t.transfer_group = uuid.uuid4()
    db.flush()
    item = next(p for p in client.get("/review/pending").json() if p["id"] == str(t.id))
    assert item["person_like"] is False


def test_aviso_importe_distinto(client, db):
    subs = db.scalar(select(Category).where(Category.name == "Suscripciones"))
    a = f.tx(db, "-2.99", description="APPLE.COM/BILL")
    b = f.tx(db, "-0.99", description="APPLE.COM/BILL")
    c = f.tx(db, "-5.00", description="OTRA COSA")
    res = client.post(f"/transactions/{a.id}/classify",
                      json={"type": "expense", "category_id": str(subs.id), "rule": {"with_amount": True}})
    assert res.status_code == 200, res.text
    pending = {p["id"]: p for p in client.get("/review/pending").json()}
    assert pending[str(b.id)]["rule_amount_mismatch"] == "2.99"
    assert pending[str(b.id)]["concept"] == "APPLE.COM/BILL"
    assert pending[str(c.id)]["rule_amount_mismatch"] is None
