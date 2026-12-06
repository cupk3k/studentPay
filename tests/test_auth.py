from crypto_utils import hash_password, verify_password


def test_right_password_verifies():
    assert verify_password("pw", hash_password("pw")) is True


def test_wrong_password_fails():
    assert verify_password("wrong", hash_password("pw")) is False


def test_register_then_login(client):
    assert client.post("/register", json={"student_id": "S9001", "password": "s3cret!"}).status_code == 201
    res = client.post("/login", json={"student_id": "S9001", "password": "s3cret!"})
    assert res.status_code == 200
    assert len(res.get_json()["session"]) == 64


def test_seeded_student_can_log_in(client):
    res = client.post("/login", json={"student_id": "S1002", "password": "correct-horse-battery"})
    assert res.status_code == 200


def test_wrong_password_login_is_401(client):
    res = client.post("/login", json={"student_id": "S1001", "password": "nope"})
    assert res.status_code == 401


def test_duplicate_register_is_409(client):
    assert client.post("/register", json={"student_id": "S1001", "password": "x"}).status_code == 409
