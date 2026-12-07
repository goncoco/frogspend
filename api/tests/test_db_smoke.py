from alembic.script import ScriptDirectory
from sqlalchemy import text

from tests.dbutil import alembic_config


def test_app_arranca(db):
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.db import get_db
    from app.main import app

    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app)
        assert client.get("/health").status_code == 200
        res = client.get("/categories", headers={"X-API-Token": settings.api_token})
        assert res.status_code == 200
        assert len(res.json()) == 15
        assert {k: v for k, v in res.json()[0].items() if k != "id"} == {"key": "super", "name": "Super", "kind": "expense", "position": 1, "color": "verde", "icon": "super"}
    finally:
        app.dependency_overrides.clear()


def test_head_aplicado(db):
    version = db.execute(text("select version_num from alembic_version")).scalar_one()
    head = ScriptDirectory.from_config(alembic_config()).get_current_head()
    assert version == head
