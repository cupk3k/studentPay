"""StudentPay routes. No crypto here: everything goes through crypto_utils.py."""

from dotenv import load_dotenv

load_dotenv()  # before crypto_utils, which reads STUDENTPAY_RECEIPT_KEY at import

import re  # noqa: E402
from pathlib import Path  # noqa: E402

from flask import Flask, jsonify, request, send_from_directory  # noqa: E402

import store  # noqa: E402
from crypto_utils import (  # noqa: E402
    new_payment_token,
    open_session_cookie,
    seal_session_cookie,
    sign_receipt,
    sign_student_token,
    verify_password,
    verify_receipt,
    verify_student_token,
    wrap_token,
)

COOKIE = "sp_session"
STATIC = Path(__file__).resolve().parent / "static"
TEST_CARDS = {"test-4242": "4242", "test-1881": "1881"}  # fake saved cards; no card numbers are ever entered


def create_app() -> Flask:
    store.init_store()
    app = Flask(__name__, static_folder=None)

    def current_student():
        """Student id from the Bearer token (API clients, tests) or the encrypted session cookie (browser)."""
        try:
            token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            if not token and request.cookies.get(COOKIE):
                token = open_session_cookie(request.cookies[COOKIE])
            return verify_student_token(token)["sub"] if token else None
        except Exception:
            return None

    def login_required():
        sid = current_student()
        if not sid or not store.get_student(sid):
            return None, (jsonify(error="login required"), 401)
        return sid, None

    def public_student(s):
        return {"id": s["id"], "name": s["name"], "programme": s["programme"]}

    def set_session(resp, value, max_age):
        resp.set_cookie(COOKIE, value, max_age=max_age, httponly=True, samesite="Strict",
                        secure=request.is_secure, path="/")
        return resp

    # ---------- pages ----------
    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/static/<path:name>")
    def static_files(name):
        return send_from_directory(STATIC, name)

    @app.get("/health")
    def health():
        return jsonify(ok=True, app="studentpay", db=store.store_kind())

    @app.get("/api/connection")
    def connection():
        tls = request.environ.get("werkzeug.socket")
        info = {"encrypted": request.is_secure, "protocol": None, "cipher": None, "db": store.store_kind()}
        if tls is not None and hasattr(tls, "version"):
            info["protocol"] = tls.version()
            info["cipher"] = (tls.cipher() or [None])[0]
        return jsonify(info)

    # ---------- auth ----------
    @app.post("/api/register")
    def register():
        body = request.get_json(silent=True) or {}
        sid, name, password = (body.get("student_id") or "").strip().upper(), (body.get("name") or "").strip(), body.get("password") or ""
        programme = (body.get("programme") or "Foundation in Science").strip()
        if not re.fullmatch(r"S\d{4}", sid):
            return jsonify(error="Student ID must look like S1234"), 400
        if not name or len(password) < 8:
            return jsonify(error="Name is required and the password needs at least 8 characters"), 400
        if store.get_student(sid):
            return jsonify(error="That student ID is already registered"), 409
        store.add_student(sid, name, programme, password)
        return jsonify(ok=True), 201

    @app.post("/api/login")
    def login():
        body = request.get_json(silent=True) or {}
        sid = (body.get("student_id") or "").strip().upper()
        s = store.get_student(sid) if sid else None
        if not s or not verify_password(body.get("password") or "", s["password_hash"]):
            return jsonify(error="Wrong student ID or password"), 401
        token = sign_student_token(s["id"], {"name": s["name"]})
        resp = jsonify(token=token, student=public_student(s))
        return set_session(resp, seal_session_cookie(token), 3600)

    @app.post("/api/logout")
    def logout():
        return set_session(jsonify(ok=True), "", 0)

    @app.get("/api/me")
    def me():
        sid, err = login_required()
        return err or jsonify(public_student(store.get_student(sid)))

    @app.post("/api/password")
    def change_password():
        sid, err = login_required()
        if err:
            return err
        body = request.get_json(silent=True) or {}
        if not verify_password(body.get("current") or "", store.get_student(sid)["password_hash"]):
            return jsonify(error="Current password is wrong"), 400
        if len(body.get("new") or "") < 8:
            return jsonify(error="The new password needs at least 8 characters"), 400
        store.set_password(sid, body["new"])
        return jsonify(ok=True)

    # ---------- fees and payments ----------
    @app.get("/api/invoices")
    def invoices():
        sid, err = login_required()
        return err or jsonify(store.list_invoices(sid))

    @app.post("/api/invoices/<iid>/pay")
    def pay(iid):
        sid, err = login_required()
        if err:
            return err
        inv = store.get_invoice(iid)
        if not inv or inv["student_id"] != sid:
            return jsonify(error="Invoice not found"), 404
        if inv["status"] == "paid":
            return jsonify(error="This invoice is already paid"), 409
        card = (request.get_json(silent=True) or {}).get("card")
        if card not in TEST_CARDS:
            return jsonify(error="Choose one of the saved test cards"), 400
        # The card token goes to the payment provider wrapped with the provider's RSA key.
        token = new_payment_token()
        wrapped = wrap_token(token)
        payment = store.record_payment(inv, TEST_CARDS[card], wrapped, sign_receipt)
        return jsonify(receipt_id=payment["receipt_id"], wrapped_token_bytes=len(wrapped)), 201

    @app.get("/api/payments")
    def payments():
        sid, err = login_required()
        if err:
            return err
        out = []
        for p in store.list_payments(sid):
            out.append({
                "receipt_id": p["receipt_id"],
                "invoice_id": p["invoice_id"],
                "amount_cents": p["amount_cents"],
                "card_last4": p["card_last4"],
                "created_at": p["created_at"],
                "signature": p["signature"],
                "signature_valid": verify_receipt(f"{p['receipt_id']}:{p['student_id']}:{p['amount_cents']}", p["signature"]),
                "wrapped_token_preview": p["wrapped_token"][:44] + "…",  # never the token itself
            })
        return jsonify(out)

    return app
