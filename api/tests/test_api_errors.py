"""Los invariantes que protege la BBDD llegan a la API como 422, no como 500."""
from decimal import Decimal

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.main import app
from app.models import Allocation, AllocationKind
from tests import factories as f


def test_invariante_roto_da_422(client, db):
    t = f.tx(db, "-80.00")

    def romper(session: Session = Depends(get_db)) -> dict:
        session.add(Allocation(transaction_id=t.id, kind=AllocationKind.mine, amount=Decimal("1.00")))
        session.flush()
        session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
        return {}

    app.add_api_route("/_test/romper", romper, methods=["POST"])
    savepoint = db.begin_nested()
    try:
        res = client.post("/_test/romper")
    finally:
        savepoint.rollback()
        db.execute(text("SET CONSTRAINTS ALL DEFERRED"))
        app.router.routes.pop()
    assert res.status_code == 422
    assert "suman" in res.json()["detail"]


def test_una_carrera_da_409(client, db, monkeypatch):
    """Dos «Crear regla» a la vez: los dos pasan la comprobación y el índice único para al segundo."""
    from app.routers import rules as rules_router

    f.tx(db, "-9.99", description="NETFLIX.COM")
    monkeypatch.setattr(rules_router, "_check_duplicate", lambda *a, **k: None)
    body = {"concept": "NETFLIX.COM", "category_id": str(f.category(db, "Suscripciones").id)}
    assert client.post("/rules", json=body).status_code == 200
    savepoint = db.begin_nested()
    try:
        res = client.post("/rules", json=body)
    finally:
        savepoint.rollback()
    assert res.status_code == 409
    assert res.json()["detail"] == "Eso acaba de cambiar. Vuelve a intentarlo."


def test_un_duplicado_que_no_es_carrera_sigue_siendo_500(client, db):
    """Dos movimientos con la misma huella no los provoca un doble toque: es un fallo y no se disfraza de 409."""
    import pytest
    from sqlalchemy.exc import IntegrityError

    t = f.tx(db, "-10.00")

    def duplicar(session: Session = Depends(get_db)) -> dict:
        session.execute(text("INSERT INTO transactions (id, account_id, booked_at, amount, amount_eur, description_raw, "
                             "type, dedup_hash) SELECT gen_random_uuid(), account_id, booked_at, amount, amount_eur, "
                             "description_raw, type, dedup_hash FROM transactions WHERE id = :id"), {"id": t.id})
        return {}

    app.add_api_route("/_test/duplicar", duplicar, methods=["POST"])
    savepoint = db.begin_nested()
    try:
        with pytest.raises(IntegrityError, match="transactions_dedup_hash_key"):
            client.post("/_test/duplicar")
    finally:
        savepoint.rollback()
        app.router.routes.pop()


def test_transactions_ignora_category(client):
    """El filtro antiguo por nombre de categoría ya no existe: renombrar no lo rompe (menor del 6b-2)."""
    assert client.get("/transactions", params={"category": "NoExiste"}).status_code == 200
