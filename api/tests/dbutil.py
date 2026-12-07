"""Utilidades de BBDD para los tests.

Los tests nunca tocan la base de la app: trabajan en `<nombre>_test` (o en
otra base con sufijo `_test`), que se borra y se recrea en cada sesión.
"""
import os
from contextlib import contextmanager
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

_ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


def test_url(db_name: str | None = None):
    base = make_url(os.environ["DATABASE_URL"])
    name = db_name or f"{base.database}_test"
    if not name.endswith("_test"):
        raise RuntimeError(f"Los tests solo usan bases *_test, no {name!r}")
    return base.set(database=name)


def alembic_config(connection=None) -> Config:
    cfg = Config(str(_ALEMBIC_INI))
    cfg.set_main_option("script_location", str(_ALEMBIC_INI.parent / "alembic"))
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def fresh_database(db_name: str | None = None) -> Engine:
    """Borra y crea la base de test vacía. Devuelve un engine contra ella."""
    url = test_url(db_name)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()
    return create_engine(url)


@contextmanager
def violates(db: Session, match: str):
    """El bloque debe romper una restricción de BBDD (inmediata o diferida).

    Corre dentro de un savepoint que se deshace, para que la transacción del
    test siga viva y el teardown del fixture `db` pueda comprobar el resto.
    """
    savepoint = db.begin_nested()
    with pytest.raises(DBAPIError, match=match):
        yield
        db.flush()
        db.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    savepoint.rollback()
    db.execute(text("SET CONSTRAINTS ALL DEFERRED"))


def upgrade(engine: Engine, revision: str = "head") -> None:
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), revision)
