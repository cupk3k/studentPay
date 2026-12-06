"""StudentPay: ALL crypto lives in this file.

WARNING: this is a deliberately vulnerable sample app for the Crypto Fire Drill demo.
The weak crypto below is planted ON PURPOSE so the scanner can find it and the drill can fix it.

Rules (so auto-fix templates work):
  - Each planted flaw sits in its own function, written on one clear line.
  - A fix replaces a whole function and keeps its name, inputs and return type.
  - Routes never call hashlib / cryptography directly; they call these helpers.
"""

import hashlib
import hmac
import os
import secrets
import ssl

import jwt
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa


# ---------------------------------------------------------------------------
# Passwords
# PLANTED FLAW (md5-password, red): passwords hashed with plain MD5, no salt.
# Fix (safe): Argon2id via argon2.PasswordHasher. hash_password AND verify_password
# are replaced together (Argon2 hashes are salted, so "hash again and compare" stops working).
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    return hashlib.md5(password.encode()).hexdigest()


def verify_password(password: str, stored: str) -> bool:
    return hmac.compare_digest(hash_password(password), stored)


# ---------------------------------------------------------------------------
# Payment token wrapping
# PLANTED FLAW (rsa-token-wrap, red / quantum): RSA-2048 OAEP. Correct today,
# but not quantum-safe, and these tokens are worth harvesting now to decrypt later.
# No template: needs a human. Suggested approach: hybrid ML-KEM-768 + X25519 to agree
# a key, then AES-256-GCM to wrap the token (needs the payment provider to support it).
# ---------------------------------------------------------------------------
_provider_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)  # simulated payment provider
_OAEP = padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def wrap_token(token: str) -> bytes:
    return _provider_key.public_key().encrypt(token.encode(), _OAEP)


def unwrap_token(blob: bytes) -> str:
    return _provider_key.decrypt(blob, _OAEP).decode()


# ---------------------------------------------------------------------------
# Good practice (green): random session ids, HMAC-SHA256 receipts with a key from env.
# ---------------------------------------------------------------------------
_RECEIPT_KEY = bytes.fromhex(os.environ.get("STUDENTPAY_RECEIPT_KEY") or secrets.token_hex(32))


def new_session_id() -> str:
    return secrets.token_hex(32)


def sign_receipt(data: str) -> str:
    return hmac.new(_RECEIPT_KEY, data.encode(), hashlib.sha256).hexdigest()


def verify_receipt(data: str, signature: str) -> bool:
    return hmac.compare_digest(sign_receipt(data), signature or "")


def new_payment_token() -> str:
    return "tok_test_" + secrets.token_hex(12)


# ---------------------------------------------------------------------------
# Student login tokens
# PLANTED FLAW (jwt-rs256, orange): JWT signed with RSA-2048 (RS256).
# No template: the post-quantum fix is ML-DSA, but JWT libraries don't support it yet -> needs a human.
# The signing key is new on every server start (restart = everyone signs in again).
# ---------------------------------------------------------------------------
_jwt_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def sign_student_token(student_id: str, claims: dict | None = None) -> str:
    return jwt.encode({**(claims or {}), "sub": student_id}, _jwt_key, algorithm="RS256")


def verify_student_token(token: str) -> dict:
    return jwt.decode(token, _jwt_key.public_key(), algorithms=["RS256"])


# ---------------------------------------------------------------------------
# Session cookie: the student JWT is encrypted before it goes into the browser cookie.
# PLANTED FLAW (fernet-aes-128, orange): Fernet = AES-128-CBC + HMAC-SHA256. Safe today, but
# AES-128 loses half its strength to a large quantum computer (Grover). Fix (safe): AES-256-GCM.
# ---------------------------------------------------------------------------
_cookie_fernet = Fernet(Fernet.generate_key())


def seal_session_cookie(token: str) -> str:
    return _cookie_fernet.encrypt(token.encode()).decode()


def open_session_cookie(value: str) -> str:
    return _cookie_fernet.decrypt(value.encode(), ttl=3600).decode()


# ---------------------------------------------------------------------------
# HTTPS for the StudentPay web app and API (encrypted transport).
# PLANTED FLAW (tls-classical-groups, red): key-exchange groups pinned to classical curves,
# which switches off the hybrid post-quantum default (X25519MLKEM768).
# Fix (safe): set_groups("X25519MLKEM768:X25519:prime256v1") (classical fallback kept).
# ---------------------------------------------------------------------------
def tls_server_context(certfile: str, keyfile: str) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(certfile, keyfile)
    ctx.set_groups("X25519:prime256v1")
    return ctx
