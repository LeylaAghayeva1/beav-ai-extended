import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["DEV_MODE"] = "true"
os.environ["AI_PROVIDER"] = "local"
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["TELEGRAM_ALERT_CHAT_ID"] = ""

import pytest
from fastapi.testclient import TestClient

from app import monitoring
from app.database import Base, engine
from app.main import app
from app.seed import seed


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    seed()
    monitoring.reset_all()
    with TestClient(app) as c:
        yield c


def login(client, username, password="beav1234"):
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['data']['token']}"}