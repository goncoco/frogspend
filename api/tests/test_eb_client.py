"""Cliente de Enable Banking (§5.2) contra respuestas inventadas: nunca llama al banco."""
import json
from datetime import date

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.importing.eb_client import EBClient, EBConsentInvalid, EBError, EBRateLimited

APP_ID = "00000000-0000-0000-0000-000000000001"


@pytest.fixture(scope="module")
def keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return pem.decode(), key.public_key()


def client_with(keypair, handler) -> tuple[EBClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return EBClient(APP_ID, keypair[0], transport=httpx.MockTransport(record)), seen


def test_firma_jwt_con_kid(keypair):
    c, seen = client_with(keypair, lambda r: httpx.Response(200, json={"transactions": []}))
    c.transactions("uid-1", date(2026, 11, 1))
    token = seen[0].headers["Authorization"].removeprefix("Bearer ")
    assert jwt.get_unverified_header(token)["kid"] == APP_ID
    claims = jwt.decode(token, keypair[1], algorithms=["RS256"], audience="api.enablebanking.com")
    assert claims["iss"] == "enablebanking.com"
    assert claims["exp"] - claims["iat"] == 3600


def test_transactions_sigue_continuation_key(keypair):
    def handler(r: httpx.Request) -> httpx.Response:
        if "continuation_key" not in r.url.params:
            return httpx.Response(200, json={"transactions": [{"entry_reference": "a"}], "continuation_key": "k2"})
        return httpx.Response(200, json={"transactions": [{"entry_reference": "b"}], "continuation_key": None})

    c, seen = client_with(keypair, handler)
    txs = c.transactions("uid-1", date(2026, 11, 1))
    assert [t["entry_reference"] for t in txs] == ["a", "b"]
    assert seen[0].url.path == "/accounts/uid-1/transactions"
    assert seen[0].url.params["date_from"] == "2026-11-01"
    assert seen[1].url.params["continuation_key"] == "k2"


def test_transactions_corta_en_max_pages(keypair):
    c, seen = client_with(keypair, lambda r: httpx.Response(200, json={"transactions": [], "continuation_key": "otra"}))
    with pytest.raises(EBError, match="demasiadas páginas"):
        c.transactions("uid-1", date(2026, 11, 1), max_pages=3)
    assert len(seen) == 3


def test_429_es_rate_limited(keypair):
    c, seen = client_with(keypair, lambda r: httpx.Response(429, json={"error": "ASPSP_RATE_LIMIT_EXCEEDED"}))
    with pytest.raises(EBRateLimited):
        c.transactions("uid-1", date(2026, 11, 1))
    assert len(seen) == 1  # sin reintentos


def test_401_es_consent_invalid(keypair):
    c, _ = client_with(keypair, lambda r: httpx.Response(401, json={"error": "EXPIRED_SESSION"}))
    with pytest.raises(EBConsentInvalid):
        c.transactions("uid-1", date(2026, 11, 1))


def test_error_no_incluye_cuerpo(keypair):
    body = {"error": "WRONG_REQUEST_PARAMETERS", "detail": "SECRETO"}
    c, _ = client_with(keypair, lambda r: httpx.Response(400, json=body))
    with pytest.raises(EBError) as exc:
        c.transactions("uid-1", date(2026, 11, 1))
    assert "SECRETO" not in str(exc.value)
    assert "400" in str(exc.value) and "WRONG_REQUEST_PARAMETERS" in str(exc.value)


def test_start_auth_y_create_session(keypair):
    def handler(r: httpx.Request) -> httpx.Response:
        if r.url.path == "/auth":
            body = json.loads(r.content)
            assert body["aspsp"] == {"name": "imagin", "country": "ES"}
            assert body["state"] == "s1" and body["psu_type"] == "personal"
            return httpx.Response(200, json={"url": "https://banco.example/auth"})
        assert json.loads(r.content) == {"code": "c1"}
        return httpx.Response(200, json={"session_id": "S", "accounts": [], "access": {"valid_until": "2027-05-26T00:00:00Z"}})

    from datetime import datetime, timezone

    c, _ = client_with(keypair, handler)
    assert c.start_auth("imagin", "ES", "https://x/eb/callback", "s1", datetime(2027, 5, 26, tzinfo=timezone.utc)) == "https://banco.example/auth"
    assert c.create_session("c1")["session_id"] == "S"
