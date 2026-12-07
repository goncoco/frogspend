import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.dbutil import fresh_database, upgrade


@pytest.fixture(scope="session")
def engine():
    eng = fresh_database()
    upgrade(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine):
    """Sesión dentro de una transacción que se deshace al acabar el test.

    Antes del rollback se fuerzan las restricciones diferidas: cualquier test
    que deje un invariante roto (p. ej. asignaciones que no suman el importe)
    falla aunque no lo compruebe él mismo.
    """
    conn = engine.connect()
    trans = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
        session.flush()
        session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    finally:
        session.close()
        trans.rollback()
        conn.close()


@pytest.fixture
def client(db, monkeypatch):
    """Cliente HTTP contra la app, con la sesión del test y un token conocido."""
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.db import get_db
    from app.main import app

    monkeypatch.setattr(settings, "api_token", "test")
    app.dependency_overrides[get_db] = lambda: db
    try:
        yield TestClient(app, headers={"X-API-Token": "test"})
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def accounts(db):
    """Las dos cuentas del seed, cada una con su periodo CSV abierto."""
    from app.models import Account, AccountChannelPeriod, Channel

    accs = {}
    for name, bank in (("imagin", "CaixaBank"), ("revolut", "Revolut")):
        acc = Account(name=name, bank=bank)
        db.add(acc)
        db.flush()
        db.add(AccountChannelPeriod(account_id=acc.id, channel=Channel.csv))
        accs[name] = acc
    db.flush()
    return accs
