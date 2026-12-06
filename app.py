"""StudentPay routes. No crypto here: everything goes through crypto_utils.py."""

import uuid

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, jsonify, request  # noqa: E402

import store  # noqa: E402
from crypto_utils import (  # noqa: E402
    hash_password,
    new_session_id,
    sign_receipt,
    verify_password,
    wrap_token,
)


def create_app() -> Flask:
    store.seed()
    app = Flask(__name__)

    def current_student():
        sid = request.headers.get("Authorization", "").removeprefix("Bearer ")
        return store.sessions.get(sid)

    @app.get("/health")
    def health():
        return jsonify(ok=True, app="studentpay")

    @app.post("/register")
    def register():
        body = request.get_json(silent=True) or {}
        student_id, password = body.get("student_id"), body.get("password")
        if not student_id or not password:
            return jsonify(error="student_id and password are required"), 400
        if student_id in store.students:
            return jsonify(error="already registered"), 409
        store.students[student_id] = hash_password(password)
        return jsonify(ok=True), 201

    @app.post("/login")
    def login():
        body = request.get_json(silent=True) or {}
        stored = store.students.get(body.get("student_id", ""))
        if not stored or not verify_password(body.get("password", ""), stored):
            return jsonify(error="bad login"), 401
        sid = new_session_id()
        store.sessions[sid] = body["student_id"]
        return jsonify(session=sid)

    @app.post("/pay")
    def pay():
        student = current_student()
        if not student:
            return jsonify(error="login required"), 401
        body = request.get_json(silent=True) or {}
        amount, card_token = body.get("amount"), body.get("card_token")
        if not isinstance(amount, (int, float)) or amount <= 0 or not card_token:
            return jsonify(error="amount and card_token are required"), 400
        receipt_id = uuid.uuid4().hex
        store.payments.append(
            {
                "receipt_id": receipt_id,
                "student_id": student,
                "amount": amount,
                "wrapped_token": wrap_token(card_token),
                "signature": sign_receipt(f"{receipt_id}:{student}:{amount}"),
            }
        )
        return jsonify(receipt_id=receipt_id), 201

    @app.get("/payments")
    def list_payments():
        student = current_student()
        if not student:
            return jsonify(error="login required"), 401
        mine = [p for p in store.payments if p["student_id"] == student]
        # Never return the wrapped token.
        return jsonify([{k: p[k] for k in ("receipt_id", "amount", "signature")} for p in mine])

    return app


if __name__ == "__main__":
    import os

    create_app().run(port=int(os.environ.get("PORT", 4002)))
