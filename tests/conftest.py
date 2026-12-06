import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402


@pytest.fixture()
def client():
    return create_app().test_client()


@pytest.fixture()
def session(client):
    res = client.post("/login", json={"student_id": "S1001", "password": "password123"})
    assert res.status_code == 200
    return res.get_json()["session"]
