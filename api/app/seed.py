"""Datos semilla: las cuentas, cada una con su periodo de canal CSV abierto. Idempotente.

Las categorías no van aquí: las crea la migración 0002 (taxonomía §6.1).
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, AccountChannelPeriod, Channel

ACCOUNTS = [
    {"name": "imagin", "bank": "CaixaBank"},
    {"name": "revolut", "bank": "Revolut"},
]


def seed(db: Session) -> dict:
    created = 0
    for acc in ACCOUNTS:
        if db.scalar(select(Account).where(Account.name == acc["name"])) is None:
            account = Account(**acc)
            db.add(account)
            db.flush()
            db.add(AccountChannelPeriod(account_id=account.id, channel=Channel.csv))
            created += 1
    db.commit()
    return {"accounts": created}
