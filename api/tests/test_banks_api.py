"""Ajustes › Bancos por la API (paso 7a): estado, encender, apagar, sincronizar y reautorizar."""
import time
from datetime import date, datetime, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import select

from app.domain import clock
from app.models import BankLink, SyncRun
from app.routers import banks as banks_router
from tests import factories

TODAY = date(2026, 11, 27)


class Bank:
    def __init__(self):
        self.calls = []
        self.txs = []

    def transactions(self, uid, date_from, max_pages=5):
        self.calls.append(("transactions", uid))
        return list(self.txs)

    def start_auth(self, aspsp_name, country, redirect_url, state, valid_until):
        self.calls.append(("auth", aspsp_name, country, state))
        return f"https://banco.example/auth?state={state}"

    def create_session(self, code):
        self.calls.append(("session", code))
        return {"session_id": "nueva", "accounts": [{"uid": "rv-pln"}, {"uid": "rv-eur"}],
                "access": {"valid_until": "2027-05-26T10:00:00+00:00"}}

    def account_details(self, uid):
        return {"currency": "EUR" if uid == "rv-eur" else "PLN"}


@pytest.fixture
def bank(client, monkeypatch):
    from app.config import settings
    from app.main import app

    fake = Bank()
    monkeypatch.setattr(clock, "today", lambda: TODAY)
    monkeypatch.setattr(settings, "eb_redirect_url", "https://finanzas.example:8443/eb/callback")
    app.dependency_overrides[banks_router.get_eb_client] = lambda: fake
    return fake


def _link(db, acc, until=datetime(2027, 5, 11, tzinfo=timezone.utc)):
    db.add(BankLink(account_id=acc.id, session_id="s", account_uid=acc.name, valid_until=until))
    db.flush()


def _by(client):
    r = client.get("/banks")
    assert r.status_code == 200
    return {b["account"]: b for b in r.json()}


def test_banks_estado_por_cuenta(client, db, accounts, bank):
    _link(db, accounts["revolut"])
    factories.tx(db, "-1.00", accounts["revolut"], booked_at=date(2026, 8, 4))
    factories.tx(db, "-1.00", accounts["imagin"], booked_at=date(2026, 8, 4))
    _link(db, accounts["imagin"], until=datetime(2026, 12, 2, tzinfo=timezone.utc))
    db.add(SyncRun(account_id=accounts["imagin"].id, run_date=date(2026, 11, 26), ok=False, error="limite"))
    db.flush()
    assert [b["account"] for b in client.get("/banks").json()] == ["revolut", "imagin"]
    b = _by(client)
    assert b["revolut"] == {
        "account": "revolut", "sync_on": False, "api_from": None, "last_csv_day": "2026-08-04",
        "consent_until": "2027-05-11", "last_run": None, "failing_days": 0, "synced_today": False,
        "enable_from": "2026-08-05", "enable_block": None, "off_from": None,
    }
    assert b["imagin"]["enable_block"] == {"code": "hueco", "desde": "2026-08-30", "falta_desde": "2026-08-05", "ultimo": "2026-08-04"}
    assert b["imagin"]["last_run"] == {"date": "2026-11-26", "ok": False, "error": "limite", "imported": 0}
    assert b["imagin"]["failing_days"] == 1
    assert b["imagin"]["consent_until"] == "2026-12-02"


def test_sync_on_hueco_409(client, db, accounts, bank):
    _link(db, accounts["imagin"])
    factories.tx(db, "-1.00", accounts["imagin"], booked_at=date(2026, 8, 4))
    r = client.post("/banks/imagin/sync-on")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "hueco"


def test_sync_on_y_off(client, db, accounts, bank):
    _link(db, accounts["revolut"])
    factories.tx(db, "-1.00", accounts["revolut"], booked_at=date(2026, 8, 4))
    assert client.post("/banks/revolut/sync-on").json() == {"api_from": "2026-08-05"}
    assert _by(client)["revolut"]["sync_on"] is True
    db.add(SyncRun(account_id=accounts["revolut"].id, run_date=date(2026, 11, 20), ok=True))
    db.flush()
    assert _by(client)["revolut"]["off_from"] == "2026-11-20"  # lo que diría la hoja de apagar
    assert client.post("/banks/revolut/sync-off").json() == {"csv_from": "2026-11-20"}
    assert _by(client)["revolut"]["sync_on"] is False


def test_cuenta_desconocida_404(client, bank):
    assert client.post("/banks/otra/sync-on").status_code == 404


def test_sync_ahora_una_vez_al_dia(client, db, accounts, bank):
    _link(db, accounts["revolut"])
    factories.tx(db, "-1.00", accounts["revolut"], booked_at=date(2026, 11, 20))
    client.post("/banks/revolut/sync-on")
    r = client.post("/banks/revolut/sync")
    assert r.status_code == 200 and r.json() == {"ok": True, "error": None, "imported": 0, "pending": 0}
    assert _by(client)["revolut"]["synced_today"] is True
    r = client.post("/banks/revolut/sync")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "ya_hoy"
    assert [c for c in bank.calls if c[0] == "transactions"] == [("transactions", "revolut")]


def test_sync_apagado_409(client, db, accounts, bank):
    assert client.post("/banks/revolut/sync").json()["detail"]["code"] == "apagado"
    assert bank.calls == []


def test_reauth_devuelve_url_con_state(client, accounts, bank):
    r = client.post("/banks/revolut/reauth")
    assert r.status_code == 200
    state = parse_qs(urlparse(r.json()["url"]).query)["state"][0]
    assert state.startswith("revolut.")
    assert bank.calls[0][:3] == ("auth", "Revolut", "ES")


def test_callback_redirige_sin_token(client, bank):
    from fastapi.testclient import TestClient
    from app.main import app

    anon = TestClient(app)
    r = anon.get("/eb/callback", params={"code": "c1", "state": "revolut.1.x"}, follow_redirects=False)
    assert r.status_code in (302, 307)
    q = parse_qs(urlparse(r.headers["location"]).query)
    assert q == {"eb_code": ["c1"], "eb_state": ["revolut.1.x"]}
    r = anon.get("/eb/callback", params={"error": "access_denied", "state": "x"}, follow_redirects=False)
    assert parse_qs(urlparse(r.headers["location"]).query) == {"eb_error": ["1"]}


def _state(client):
    url = client.post("/banks/revolut/reauth").json()["url"]
    return parse_qs(urlparse(url).query)["state"][0]


def test_callback_actualiza_link(client, db, accounts, bank):
    _link(db, accounts["revolut"])
    r = client.post("/banks/callback", json={"code": "c1", "state": _state(client)})
    assert r.status_code == 200 and r.json() == {"account": "revolut", "consent_until": "2027-05-26"}
    link = db.scalar(select(BankLink).where(BankLink.account_id == accounts["revolut"].id))
    assert (link.session_id, link.account_uid) == ("nueva", "rv-eur")


def test_callback_state_falso_400_sin_llamar(client, accounts, bank):
    state = _state(client)
    forged = state.rsplit(".", 1)[0] + ".0000"
    bank.calls.clear()
    assert client.post("/banks/callback", json={"code": "c1", "state": forged}).status_code == 400
    assert client.post("/banks/callback", json={"code": "c1", "state": "basura"}).status_code == 400
    assert bank.calls == []


def test_callback_state_caducado_400(client, accounts, bank, monkeypatch):
    state = _state(client)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 31 * 60)
    bank.calls.clear()
    assert client.post("/banks/callback", json={"code": "c1", "state": state}).status_code == 400
    assert bank.calls == []


def test_sin_token_401(bank):
    from fastapi.testclient import TestClient
    from app.main import app

    assert TestClient(app).get("/banks").status_code == 401
