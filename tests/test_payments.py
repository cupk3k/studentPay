from crypto_utils import sign_receipt, unwrap_token, wrap_token


def test_token_wrap_round_trips():
    assert unwrap_token(wrap_token("tok_test_4242")) == "tok_test_4242"


def test_receipt_signature_is_stable():
    assert sign_receipt("r1:S1001:100") == sign_receipt("r1:S1001:100")
    assert sign_receipt("r1:S1001:100") != sign_receipt("r1:S1001:101")


def test_pay_then_list_never_shows_token(client, session):
    auth = {"Authorization": f"Bearer {session}"}
    res = client.post("/pay", json={"amount": 1250.0, "card_token": "tok_test_4242"}, headers=auth)
    assert res.status_code == 201
    listed = client.get("/payments", headers=auth)
    assert listed.status_code == 200
    body = listed.get_json()
    assert body[0]["amount"] == 1250.0
    assert "tok_test_4242" not in listed.get_data(as_text=True)
    assert "wrapped_token" not in body[0]


def test_pay_requires_login(client):
    assert client.post("/pay", json={"amount": 10, "card_token": "t"}).status_code == 401
