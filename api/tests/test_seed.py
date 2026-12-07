from sqlalchemy import func, select

from app.models import Account, AccountChannelPeriod, Channel
from app.seed import seed


def test_seed_crea_cuenta_con_periodo_csv(db):
    first = seed(db)
    assert first == {"accounts": 2}
    periods = db.scalars(select(AccountChannelPeriod)).all()
    assert len(periods) == 2
    assert all(p.channel == Channel.csv and p.valid_from is None and p.valid_to is None for p in periods)

    assert seed(db) == {"accounts": 0}
    assert db.scalar(select(func.count()).select_from(Account)) == 2
    assert db.scalar(select(func.count()).select_from(AccountChannelPeriod)) == 2
