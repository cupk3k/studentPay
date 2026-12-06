import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("STUDENTPAY_DB", "memory")  # STUDENTPAY_DB=mariadb runs the same tests on MariaDB
if os.environ["STUDENTPAY_DB"] == "mariadb":
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")

from app import create_app  # noqa: E402
import store  # noqa: E402


@pytest.fixture(scope="session")
def app():
    a = create_app()
    yield a
    store.close_store()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def token(client):
    res = client.post("/api/login", json={"student_id": "S1001", "password": "password123"})
    assert res.status_code == 200
    return res.get_json()["token"]


@pytest.fixture()
def auth(token):
    return {"Authorization": f"Bearer {token}"}
