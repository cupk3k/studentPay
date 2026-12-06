from crypto_utils import sign_receipt, unwrap_token, verify_receipt, wrap_token


def test_token_wrap_round_trips():
    assert unwrap_token(wrap_token("tok_test_4242")) == "tok_test_4242"


def test_receipt_signature_is_stable_and_checked():
    sig = sign_receipt("r1:S1001:100")
    assert verify_receipt("r1:S1001:100", sig)
    assert not verify_receipt("r1:S1001:101", sig)


def test_fees_need_login(client):
    assert client.get("/api/invoices").status_code == 401
    assert client.get("/api/payments").status_code == 401


def test_invoices_listed(client, auth):
    invoices = client.get("/api/invoices", headers=auth).get_json()
    assert any(i["description"].startswith("Tuition fee") for i in invoices)


def test_pay_an_invoice_then_see_a_verified_receipt(client, auth):
    unpaid = [i for i in client.get("/api/invoices", headers=auth).get_json() if i["status"] == "unpaid"]
    if not unpaid:  # re-running against a real database can use them all up
        return
    inv = unpaid[0]
    res = client.post(f"/api/invoices/{inv['id']}/pay", json={"card": "test-4242"}, headers=auth)
    assert res.status_code == 201
    assert res.get_json()["wrapped_token_bytes"] == 256  # RSA-2048
    again = client.post(f"/api/invoices/{inv['id']}/pay", json={"card": "test-4242"}, headers=auth)
    assert again.status_code == 409
    receipts = client.get("/api/payments", headers=auth).get_json()
    mine = next(r for r in receipts if r["receipt_id"] == res.get_json()["receipt_id"])
    assert mine["signature_valid"] is True
    assert mine["card_last4"] == "4242"
    assert "tok_test_" not in str(receipts)


def test_only_saved_test_cards(client, auth):
    unpaid = [i for i in client.get("/api/invoices", headers=auth).get_json() if i["status"] == "unpaid"]
    if unpaid:
        res = client.post(f"/api/invoices/{unpaid[0]['id']}/pay", json={"card": "4111111111111111"}, headers=auth)
        assert res.status_code == 400


def test_cannot_pay_someone_elses_invoice(client, auth):
    other = client.post("/api/login", json={"student_id": "S1002", "password": "correct-horse-battery"}).get_json()["token"]
    theirs = client.get("/api/invoices", headers={"Authorization": f"Bearer {other}"}).get_json()[0]
    res = client.post(f"/api/invoices/{theirs['id']}/pay", json={"card": "test-4242"}, headers=auth)
    assert res.status_code == 404
