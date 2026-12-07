"""Ajustes › Bancos (§5.2, §5.4 y §9, paso 7a): estado del sync, encender y apagar,
sincronizar una vez al día y reautorizar el permiso del banco.

Reautorizar: la app pide a Enable Banking la URL del banco con un `state` firmado
(cuenta, hora y HMAC con API_TOKEN, válido 30 min). El banco vuelve a GET /eb/callback,
que no lleva token porque es una navegación del navegador: solo redirige a la app,
y la app manda el código con su token a POST /banks/callback, que comprueba el state
antes de llamar al banco.
"""
import hashlib
import hmac
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.domain import clock
from app.domain.sync_periods import SyncBlocked, api_period, csv_back_from, disable_sync, enable_check, enable_sync
from app.importing.eb_client import EBClient, EBError
from app.models import Account, BankLink, SyncRun, Transaction
from app.sync import eur_account, failing_days, link_session, sync_account, today_run

router = APIRouter()
callback_router = APIRouter()  # sin token: lo abre el navegador al volver del banco

ORDER = ("revolut", "imagin")
ASPSP = {"imagin": ("imagin", "ES"), "revolut": ("Revolut", "ES")}  # como en la prueba del paso 1
STATE_TTL = 30 * 60
CONSENT_DAYS = 179


def get_eb_client() -> EBClient:
    try:
        return EBClient.from_settings()
    except (EBError, OSError):
        raise HTTPException(503, "Enable Banking no está configurado en el servidor") from None


def _iso(d: date | datetime | None) -> str | None:
    if isinstance(d, datetime):
        d = d.date()
    return d.isoformat() if d else None


def _blocked(e: SyncBlocked) -> HTTPException:
    return HTTPException(409, {"code": e.code, **{k: _iso(v) for k, v in e.detail.items()}})


def _account(db: Session, name: str) -> Account:
    account = db.scalar(select(Account).where(Account.name == name))
    if account is None:
        raise HTTPException(404, f"Cuenta {name!r} no existe")
    return account


def _bank_out(db: Session, account: Account, today: date) -> dict:
    period = api_period(db, account)
    link = db.scalar(select(BankLink).where(BankLink.account_id == account.id))
    last_run = db.scalar(select(SyncRun).where(SyncRun.account_id == account.id)
                         .order_by(SyncRun.run_date.desc(), SyncRun.id.desc()).limit(1))
    last_csv = db.scalar(select(func.max(Transaction.booked_at)).where(
        Transaction.account_id == account.id, Transaction.external_id.is_(None)))
    enable_from, block = None, None
    if period is None:
        try:
            enable_from = _iso(enable_check(db, account, today))
        except SyncBlocked as e:
            block = {"code": e.code, **{k: _iso(v) for k, v in e.detail.items()}}
    return {
        "account": account.name,
        "sync_on": period is not None,
        "api_from": _iso(period.valid_from) if period else None,
        "last_csv_day": _iso(last_csv),
        "consent_until": _iso(link.valid_until) if link else None,
        "last_run": {"date": _iso(last_run.run_date), "ok": last_run.ok, "error": last_run.error,
                     "imported": last_run.imported} if last_run else None,
        "failing_days": failing_days(db, account, today),
        "synced_today": today_run(db, account, today) is not None,
        "enable_from": enable_from,
        "enable_block": block,
        "off_from": _iso(csv_back_from(db, account, period)) if period else None,
    }


@router.get("/banks")
def list_banks(db: Session = Depends(get_db)) -> list[dict]:
    today = clock.today()
    accounts = {a.name: a for a in db.scalars(select(Account))}
    return [_bank_out(db, accounts[n], today) for n in ORDER if n in accounts]


@router.post("/banks/{name}/sync-on")
def sync_on(name: str, db: Session = Depends(get_db)) -> dict:
    account = _account(db, name)
    try:
        start = enable_sync(db, account, clock.today())
    except SyncBlocked as e:
        raise _blocked(e) from None
    db.commit()
    return {"api_from": _iso(start)}


@router.post("/banks/{name}/sync-off")
def sync_off(name: str, db: Session = Depends(get_db)) -> dict:
    account = _account(db, name)
    try:
        csv_from = disable_sync(db, account, clock.today())
    except SyncBlocked as e:
        raise _blocked(e) from None
    db.commit()
    return {"csv_from": _iso(csv_from)}


@router.post("/banks/{name}/sync")
def sync_now(name: str, db: Session = Depends(get_db), client: EBClient = Depends(get_eb_client)) -> dict:
    account = _account(db, name)
    today = clock.today()
    if today_run(db, account, today) is not None:
        raise HTTPException(409, {"code": "ya_hoy"})
    run = sync_account(db, client, account, today)
    if run is None:
        raise HTTPException(409, {"code": "apagado"})
    db.commit()
    return {"ok": run.ok, "error": run.error, "imported": run.imported, "pending": run.pending}


def _sign(payload: str) -> str:
    return hmac.new(settings.api_token.encode(), payload.encode(), hashlib.sha256).hexdigest()


def _state_account(state: str) -> str | None:
    """La cuenta del state si la firma vale y no ha caducado."""
    try:
        name, stamp, sig = state.split(".")
        age = time.time() - int(stamp)
    except ValueError:
        return None
    if not hmac.compare_digest(sig, _sign(f"{name}.{stamp}")) or not 0 <= age <= STATE_TTL:
        return None
    return name


@router.post("/banks/{name}/reauth")
def reauth(name: str, db: Session = Depends(get_db), client: EBClient = Depends(get_eb_client)) -> dict:
    _account(db, name)
    if not settings.eb_redirect_url:
        raise HTTPException(503, "EB_REDIRECT_URL no configurado en el servidor")
    payload = f"{name}.{int(time.time())}"
    aspsp, country = ASPSP[name]
    valid_until = datetime.now(timezone.utc) + timedelta(days=CONSENT_DAYS)
    try:
        url = client.start_auth(aspsp, country, settings.eb_redirect_url, f"{payload}.{_sign(payload)}", valid_until)
    except EBError as e:
        raise HTTPException(502, f"El banco no ha dado la dirección para autorizar ({e})") from None
    return {"url": url}


class CallbackIn(BaseModel):
    code: str
    state: str


@router.post("/banks/callback")
def callback(body: CallbackIn, db: Session = Depends(get_db), client: EBClient = Depends(get_eb_client)) -> dict:
    name = _state_account(body.state)
    if name is None:
        raise HTTPException(400, "La vuelta del banco no vale o ha caducado. Vuelve a pulsar Reautorizar.")
    account = _account(db, name)
    try:
        session = client.create_session(body.code)
        uid = eur_account(client, name, [a["uid"] for a in session["accounts"]])
    except EBError as e:
        raise HTTPException(502, f"El banco no ha aceptado el permiso ({e})") from None
    until = datetime.fromisoformat(session["access"]["valid_until"].replace("Z", "+00:00"))
    link_session(db, account, session["session_id"], uid, until)
    db.commit()
    return {"account": name, "consent_until": _iso(until)}


@callback_router.get("/eb/callback")
def eb_callback(code: str | None = None, state: str | None = None, error: str | None = None) -> RedirectResponse:
    if error or not code or not state:
        return RedirectResponse("/?" + urlencode({"eb_error": "1"}), status_code=302)
    return RedirectResponse("/?" + urlencode({"eb_code": code, "eb_state": state}), status_code=302)
