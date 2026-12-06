import secrets

from crypto_utils import (
    hash_password,
    open_session_cookie,
    seal_session_cookie,
    sign_student_token,
    verify_password,
    verify_student_token,
)


def test_right_password_verifies():
    assert verify_password("pw", hash_password("pw")) is True


def test_wrong_password_fails():
    assert verify_password("wrong", hash_password("pw")) is False


def test_student_token_round_trips():
    assert verify_student_token(sign_student_token("S1001", {"name": "x"}))["sub"] == "S1001"


def test_session_cookie_seals_and_opens():
    sealed = seal_session_cookie("a.b.c")
    assert sealed != seal_session_cookie("a.b.c")
    assert open_session_cookie(sealed) == "a.b.c"


def test_ui_is_served(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"<title>StudentPay</title>" in res.data


def test_login_sets_encrypted_httponly_cookie(client):
    res = client.post("/api/login", json={"student_id": "S1001", "password": "password123"})
    assert res.status_code == 200
    raw = res.headers["Set-Cookie"]
    assert raw.startswith("sp_session=")
    assert "HttpOnly" in raw and "SameSite=Strict" in raw
    value = raw.split(";")[0].split("=", 1)[1]
    assert not value.startswith("eyJ"), "cookie must not be a readable JWT"


def test_cookie_alone_signs_you_in(client):
    client.post("/api/login", json={"student_id": "S1002", "password": "correct-horse-battery"})
    res = client.get("/api/me")  # test client keeps the cookie
    assert res.status_code == 200
    assert res.get_json()["id"] == "S1002"


def test_tampered_cookie_is_refused(client):
    client.set_cookie("sp_session", seal_session_cookie("not-a-jwt")[:-4] + "AAAA")
    assert client.get("/api/me").status_code == 401


def test_register_then_login(client):
    sid = f"S{secrets.randbelow(9000) + 1000}"
    while client.post("/api/register", json={"student_id": sid, "name": "New Student", "password": "s3cret-pass"}).status_code == 409:
        sid = f"S{secrets.randbelow(9000) + 1000}"
    res = client.post("/api/login", json={"student_id": sid, "password": "s3cret-pass"})
    assert res.status_code == 200


def test_register_validates_input(client):
    assert client.post("/api/register", json={"student_id": "X1", "name": "A", "password": "longenough"}).status_code == 400
    assert client.post("/api/register", json={"student_id": "S1001", "name": "A", "password": "longenough"}).status_code == 409


def test_wrong_password_login_is_401(client):
    assert client.post("/api/login", json={"student_id": "S1001", "password": "nope"}).status_code == 401


def test_change_password_and_back(client, auth):
    assert client.post("/api/password", json={"current": "password123", "new": "changed-pass-1"}, headers=auth).status_code == 200
    assert client.post("/api/login", json={"student_id": "S1001", "password": "changed-pass-1"}).status_code == 200
    assert client.post("/api/password", json={"current": "changed-pass-1", "new": "password123"}, headers=auth).status_code == 200


def test_logout_clears_cookie(client):
    res = client.post("/api/logout")
    assert "sp_session=;" in res.headers["Set-Cookie"]
