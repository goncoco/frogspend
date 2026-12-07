"""Cliente de Enable Banking (§5.2 de la spec v2).

Cada petición va firmada con la clave privada de la aplicación (JWT RS256 con
`kid` = id de la aplicación): sin la clave, un `session_id` no sirve de nada.
Los errores dicen el código HTTP y el código de error de Enable Banking, nunca
el cuerpo entero, para que no acabe ningún dato de cuentas en un log.
Sin reintentos: un 429 de imagin significa "no más consultas hoy".
"""
import time
from datetime import date, datetime
from pathlib import Path

import httpx
import jwt

API = "https://api.enablebanking.com"


class EBError(Exception):
    """Fallo hablando con Enable Banking."""


class EBRateLimited(EBError):
    """El banco no admite más consultas hoy (429)."""


class EBConsentInvalid(EBError):
    """El permiso del banco ha caducado o no vale (401/403)."""


class EBClient:
    def __init__(self, app_id: str, private_key: str, transport: httpx.BaseTransport | None = None):
        self._app_id = app_id
        self._key = private_key
        self._http = httpx.Client(base_url=API, timeout=30, transport=transport)

    @classmethod
    def from_settings(cls) -> "EBClient":
        from app.config import settings

        if not settings.eb_app_id:
            raise EBError("EB_APP_ID no configurado en el servidor")
        key = Path(settings.eb_key_dir) / f"{settings.eb_app_id}.pem"
        return cls(settings.eb_app_id, key.read_text())

    def _headers(self) -> dict:
        now = int(time.time())
        token = jwt.encode(
            {"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": now, "exp": now + 3600},
            self._key,
            algorithm="RS256",
            headers={"kid": self._app_id},
        )
        return {"Authorization": f"Bearer {token}"}

    def _call(self, method: str, path: str, **kw) -> dict:
        try:
            r = self._http.request(method, path, headers=self._headers(), **kw)
        except httpx.HTTPError as e:
            raise EBError(f"sin respuesta de Enable Banking ({type(e).__name__})") from None
        if r.status_code < 400:
            return r.json()
        try:
            code = r.json().get("error") or ""
        except ValueError:
            code = ""
        msg = f"HTTP {r.status_code} {code}".strip()
        if r.status_code == 429:
            raise EBRateLimited(msg)
        if r.status_code in (401, 403) or code == "EXPIRED_SESSION":
            raise EBConsentInvalid(msg)
        raise EBError(msg)

    def transactions(self, account_uid: str, date_from: date, max_pages: int = 5) -> list[dict]:
        txs: list[dict] = []
        params: dict = {"date_from": date_from.isoformat()}
        for _ in range(max_pages):
            page = self._call("GET", f"/accounts/{account_uid}/transactions", params=params)
            txs.extend(page.get("transactions") or [])
            key = page.get("continuation_key")
            if not key:
                return txs
            params = {"date_from": date_from.isoformat(), "continuation_key": key}
        raise EBError("demasiadas páginas")

    def account_details(self, account_uid: str) -> dict:
        return self._call("GET", f"/accounts/{account_uid}/details")

    def start_auth(self, aspsp_name: str, country: str, redirect_url: str, state: str, valid_until: datetime) -> str:
        body = {
            "access": {"valid_until": valid_until.isoformat()},
            "aspsp": {"name": aspsp_name, "country": country},
            "state": state,
            "redirect_url": redirect_url,
            "psu_type": "personal",
        }
        return self._call("POST", "/auth", json=body)["url"]

    def create_session(self, code: str) -> dict:
        return self._call("POST", "/sessions", json={"code": code})
