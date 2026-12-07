"""Pasada diaria del sync con Enable Banking (§5.2).

Una pasada al día por cuenta, la haga el cron o el botón «Sincronizar», lo que llegue
antes: imagin corta tras unas pocas consultas al día. Pide desde el último movimiento
de la cuenta menos 7 días (acotado a lo que da el banco), convierte con el adaptador y
guarda por el mismo pipeline que un CSV. Si algo falla no guarda nada de esa cuenta,
no reintenta y deja la pasada con su motivo para que Ajustes › Bancos lo enseñe.
"""
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.sync_periods import HISTORY_DAYS, api_period
from app.importing.base import ParserError
from app.importing.eb_client import EBConsentInvalid, EBError, EBRateLimited
from app.importing.enable_banking import to_parsed_rows
from app.models import Account, BankLink, Channel, SyncRun, Transaction
from app.pipeline.run import persist_rows

LOOKBACK_DAYS = 7
# Páginas por pasada: imagin corta tras unas 4 consultas al día y no puede gastarlas todas en una
MAX_PAGES = {"imagin": 3, "revolut": 5}


def _error_code(e: Exception) -> str:
    if isinstance(e, EBRateLimited):
        return "limite"
    if isinstance(e, EBConsentInvalid):
        return "permiso"
    if isinstance(e, ParserError):
        return "formato"
    if isinstance(e, EBError) and str(e).startswith("sin respuesta"):
        return "red"
    if isinstance(e, EBError) and str(e) == "demasiadas páginas":
        return "paginas"
    return "otro"


def today_run(db: Session, account: Account, today: date) -> SyncRun | None:
    return db.scalar(select(SyncRun).where(SyncRun.account_id == account.id, SyncRun.run_date == today)
                     .order_by(SyncRun.id.desc()).limit(1))


def date_from(db: Session, account: Account, period_start: date, today: date) -> date | None:
    """Desde dónde pedir: el último movimiento menos 7 días, acotado a lo que da el banco.
    None si el banco ya no llega al día siguiente al último movimiento: quedaría un hueco."""
    last = db.scalar(select(func.max(Transaction.booked_at)).where(Transaction.account_id == account.id))
    first_missing = last + timedelta(days=1) if last else period_start
    start = (last or period_start) - timedelta(days=LOOKBACK_DAYS)
    days = HISTORY_DAYS.get(account.name)
    if days is None:
        return start
    reach = today - timedelta(days=days)
    return None if first_missing < reach else max(start, reach)


def sync_account(db: Session, client, account: Account, today: date) -> SyncRun | None:
    """Una pasada de esta cuenta. None si no tiene el sync encendido o no tiene permiso. No hace commit."""
    done = today_run(db, account, today)
    if done is not None:
        return done
    period = api_period(db, account)
    link = db.scalar(select(BankLink).where(BankLink.account_id == account.id))
    if period is None or link is None:
        return None
    run = SyncRun(account_id=account.id, run_date=today, ok=True, imported=0, pending=0)
    since = date_from(db, account, period.valid_from, today)
    if since is None:
        # Sin llamar al banco: lo que falta solo puede llegar por CSV (apagar y subirlo)
        run.ok, run.error = False, "hueco"
        db.add(run)
        db.flush()
        return run
    try:
        txs = client.transactions(link.account_uid, since, max_pages=MAX_PAGES.get(account.name, 5))
        rows, _ = to_parsed_rows(account.name, txs, today)
        with db.begin_nested():
            result = persist_rows(db, account, rows, source="enable_banking", file_name=None,
                                  channel=Channel.api, rows_in_file=len(txs))
        run.imported, run.pending = result["imported"], result["pending"]
    except (EBError, ParserError) as e:
        run.ok, run.error = False, _error_code(e)
    db.add(run)
    db.flush()
    return run


def sync_all(db: Session, client, today: date) -> list[SyncRun]:
    """Todas las cuentas con el sync encendido. Un error en una no para la otra; commit por cuenta."""
    runs = []
    for account in db.scalars(select(Account).order_by(Account.name)).all():
        try:
            run = sync_account(db, client, account, today)
        except Exception:
            db.rollback()
            run = SyncRun(account_id=account.id, run_date=today, ok=False, error="otro")
            db.add(run)
            db.flush()
        if run is not None:
            runs.append(run)
        db.commit()
    return runs


def failing_days(db: Session, account: Account, today: date) -> int:
    """Días seguidos con la pasada fallida, contando hasta hoy o, si hoy aún no ha pasado, hasta ayer."""
    runs = db.scalars(select(SyncRun).where(SyncRun.account_id == account.id).order_by(SyncRun.run_date.desc(), SyncRun.id.desc())).all()
    last_by_day: dict[date, bool] = {}
    for r in runs:
        last_by_day.setdefault(r.run_date, r.ok)
    day = today if today in last_by_day else today - timedelta(days=1)
    count = 0
    while last_by_day.get(day) is False:
        count += 1
        day -= timedelta(days=1)
    return count


def link_session(db: Session, account: Account, session_id: str, account_uid: str, valid_until: datetime) -> BankLink:
    """Crea o actualiza el permiso de la cuenta (reautorizar o cargar las sesiones de la prueba)."""
    link = db.scalar(select(BankLink).where(BankLink.account_id == account.id))
    if link is None:
        link = BankLink(account_id=account.id)
        db.add(link)
    link.session_id, link.account_uid, link.valid_until = session_id, account_uid, valid_until
    db.flush()
    return link


def eur_account(client, bank: str, account_uids: list[str]) -> str:
    """La cuenta en euros de la sesión. imagin tiene una sola (y cada consulta cuenta); Revolut, también la PLN."""
    if len(account_uids) == 1:
        return account_uids[0]
    euros = [uid for uid in account_uids if client.account_details(uid).get("currency") == "EUR"]
    if len(euros) != 1:
        raise EBError(f"{bank}: se esperaba una cuenta en EUR y hay {len(euros)}")
    return euros[0]


BANK_ACCOUNTS = {"imagin": "imagin", "Revolut": "revolut"}  # nombre del banco en Enable Banking → cuenta


def load_sessions(db: Session, client, path: Path) -> list[str]:
    """Carga las sesiones de la prueba del paso 1 (eb_sessions.json). Devuelve las cuentas enlazadas."""
    linked = []
    for bank, s in json.loads(path.read_text()).items():
        account = db.scalar(select(Account).where(Account.name == BANK_ACCOUNTS[bank]))
        uid = eur_account(client, bank, s["accounts"])
        link_session(db, account, s["session_id"], uid, datetime.fromisoformat(s["valid_until"].replace("Z", "+00:00")))
        linked.append(account.name)
    db.commit()
    return linked
