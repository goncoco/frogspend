"""Encender y apagar el sync de una cuenta: la frontera entre CSV y banco (§5.4).

- Encender abre la API desde el día siguiente al último movimiento de la cuenta y cierra
  ahí el CSV. Se niega si el banco no llega tan atrás (`hueco`) o si el último movimiento
  es de hoy (`csv_hoy`): lo que entre hoy después de exportar no lo traería nadie.
- Apagar cierra la API en el día de la última pasada buena: la pasada del día D trae
  hasta D−1 (solo días cerrados), así que el CSV vuelve desde D sin perder ni repetir
  nada. Si no hubo ninguna pasada buena desde que se encendió, se deshace el encendido.

La BBDD (EXCLUDE) sigue siendo la red: dos periodos de una cuenta nunca se solapan.
"""
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Account, AccountChannelPeriod, BankLink, Channel, ImportBatch, SyncRun, Transaction

# Días hacia atrás que da cada banco por la API (prueba del paso 1). None = sin límite que importe
HISTORY_DAYS = {"imagin": 89, "revolut": None}
_MADRID = ZoneInfo("Europe/Madrid")


class SyncBlocked(Exception):
    def __init__(self, code: str, **detail):
        super().__init__(code)
        self.code = code
        self.detail = detail


def _open(db: Session, account: Account, channel: Channel) -> AccountChannelPeriod | None:
    return db.scalar(select(AccountChannelPeriod).where(
        AccountChannelPeriod.account_id == account.id, AccountChannelPeriod.channel == channel,
        AccountChannelPeriod.valid_to.is_(None),
    ))


def api_period(db: Session, account: Account) -> AccountChannelPeriod | None:
    return _open(db, account, Channel.api)


def enable_check(db: Session, account: Account, today: date) -> date:
    """El día desde el que lo traería el banco, o SyncBlocked con el motivo."""
    if api_period(db, account) is not None:
        raise SyncBlocked("ya_encendido")
    link = db.scalar(select(BankLink).where(BankLink.account_id == account.id))
    if link is None or link.valid_until.date() < today:
        raise SyncBlocked("sin_permiso")
    last = db.scalar(select(func.max(Transaction.booked_at)).where(Transaction.account_id == account.id))
    if last is None:
        raise SyncBlocked("sin_movimientos")
    # Si el último CSV se importó el mismo día de su último movimiento, ese día puede estar a medias
    # (se exportó a mitad de día) y lo que entrara después no lo traería nadie
    imported = db.scalar(select(func.max(ImportBatch.imported_at)).where(ImportBatch.source == f"csv_{account.name}"))
    if last >= today or (imported is not None and last >= imported.astimezone(_MADRID).date()):
        raise SyncBlocked("csv_hoy", ultimo=last)
    csv = _open(db, account, Channel.csv)
    start = last + timedelta(days=1)
    if csv is not None and csv.valid_from is not None:
        start = max(start, csv.valid_from)
    days = HISTORY_DAYS.get(account.name)
    if days is not None and start < today - timedelta(days=days):
        raise SyncBlocked("hueco", desde=today - timedelta(days=days), falta_desde=start, ultimo=last)
    return start


def enable_sync(db: Session, account: Account, today: date) -> date:
    start = enable_check(db, account, today)
    csv = _open(db, account, Channel.csv)
    if csv is not None and csv.valid_from == start:
        # El CSV no llegó a tener ningún día: se quita, y la API anterior sigue si acababa justo ahí
        db.delete(csv)
        db.flush()
        prev = db.scalar(select(AccountChannelPeriod).where(
            AccountChannelPeriod.account_id == account.id, AccountChannelPeriod.channel == Channel.api,
            AccountChannelPeriod.valid_to == start,
        ))
        if prev is not None:
            prev.valid_to = None
            db.flush()
            return start
    elif csv is not None:
        csv.valid_to = start
    db.add(AccountChannelPeriod(account_id=account.id, channel=Channel.api, valid_from=start, valid_to=None))
    db.flush()
    return start


def csv_back_from(db: Session, account: Account, api: AccountChannelPeriod) -> date | None:
    """Desde cuándo volvería el CSV al apagar: el día de la última pasada buena (trajo hasta el anterior)."""
    return db.scalar(select(func.max(SyncRun.run_date)).where(
        SyncRun.account_id == account.id, SyncRun.ok, SyncRun.run_date > api.valid_from,
    ))


def disable_sync(db: Session, account: Account, today: date) -> date | None:
    """Desde cuándo vuelve el CSV, o None si se deshizo el encendido (el CSV sigue como estaba)."""
    api = api_period(db, account)
    if api is None:
        raise SyncBlocked("ya_apagado")
    last_ok = csv_back_from(db, account, api)
    if last_ok is None:
        csv = db.scalar(select(AccountChannelPeriod).where(
            AccountChannelPeriod.account_id == account.id, AccountChannelPeriod.channel == Channel.csv,
            AccountChannelPeriod.valid_to == api.valid_from,
        ))
        db.delete(api)
        db.flush()
        if csv is not None:
            csv.valid_to = None
        else:
            db.add(AccountChannelPeriod(account_id=account.id, channel=Channel.csv, valid_from=api.valid_from))
        db.flush()
        return None
    api.valid_to = last_ok
    db.flush()
    db.add(AccountChannelPeriod(account_id=account.id, channel=Channel.csv, valid_from=last_ok, valid_to=None))
    db.flush()
    return last_ok
