"""Data layer. Two backends with the same functions:
  - "mariadb" (default): the real database, over TLS (started by scripts/db.sh, settings in db/mariadb.cnf)
  - "memory": no database, for unit tests and the drill's test runs (STUDENTPAY_DB=memory)

Passwords are stored as hash_password() output; card tokens are stored only RSA-wrapped.
All students and amounts are fake.
"""

from __future__ import annotations

import base64
import os
import threading
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from crypto_utils import hash_password, verify_password

HERE = Path(__file__).resolve().parent
PASSWORD_CHECK = "studentpay-password-scheme-check"


# ---------------------------------------------------------------------------
# Seed data
# ---------------------------------------------------------------------------
def _day(offset: int) -> str:
    return (date.today() + timedelta(days=offset)).isoformat()


SEED_STUDENTS = [
    # S1001 uses a deliberately common password for the fix-checker attack test.
    {"id": "S1001", "name": "Ahmad Test", "programme": "BSc (Hons) Computer Science", "password": "password123"},
    {"id": "S1002", "name": "Chloe Sample", "programme": "Diploma in Business", "password": "correct-horse-battery"},
]


def _seed_invoices():
    return [
        ("S1001", "Tuition fee, January 2027 semester", 685000, _day(20)),
        ("S1001", "Hostel fee, January 2027 semester", 120000, _day(20)),
        ("S1001", "Library late return fine", 1500, _day(-10)),
        ("S1002", "Tuition fee, January 2027 semester", 420000, _day(25)),
        ("S1002", "Science lab fee", 35000, _day(-5)),
    ]


# ---------------------------------------------------------------------------
# Memory backend
# ---------------------------------------------------------------------------
class MemoryBackend:
    kind = "memory"

    def __init__(self):
        self.wipe()

    def wipe(self):
        self.students, self.invoices, self.payments, self.meta = {}, {}, [], {}

    def close(self):
        pass

    def get_meta(self, k):
        return self.meta.get(k)

    def set_meta(self, k, v):
        self.meta[k] = v

    def count_students(self):
        return len(self.students)

    def insert_student(self, s):
        self.students[s["id"]] = dict(s)

    def get_student(self, sid):
        s = self.students.get(sid)
        return dict(s) if s else None

    def set_password_hash(self, sid, h):
        self.students[sid]["password_hash"] = h

    def insert_invoice(self, inv):
        self.invoices[inv["id"]] = dict(inv)

    def get_invoice(self, iid):
        inv = self.invoices.get(iid)
        return dict(inv) if inv else None

    def list_invoices(self, sid):
        return sorted((dict(i) for i in self.invoices.values() if i["student_id"] == sid), key=lambda i: i["due_date"])

    def mark_paid(self, iid):
        self.invoices[iid]["status"] = "paid"

    def insert_payment(self, p):
        self.payments.append(dict(p))

    def list_payments(self, sid):
        return sorted((dict(p) for p in self.payments if p["student_id"] == sid), key=lambda p: p["created_at"], reverse=True)


# ---------------------------------------------------------------------------
# MariaDB backend (encrypted connection, CA-verified)
# ---------------------------------------------------------------------------
SCHEMA = [
    """CREATE TABLE IF NOT EXISTS meta (
         k VARCHAR(64) PRIMARY KEY,
         v TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS students (
         id VARCHAR(16) PRIMARY KEY,
         name VARCHAR(120) NOT NULL,
         programme VARCHAR(120) NOT NULL,
         password_hash VARCHAR(255) NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS invoices (
         id CHAR(32) PRIMARY KEY,
         student_id VARCHAR(16) NOT NULL,
         description VARCHAR(200) NOT NULL,
         amount_cents INT NOT NULL,
         due_date CHAR(10) NOT NULL,
         status VARCHAR(10) NOT NULL DEFAULT 'unpaid',
         FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE)""",
    """CREATE TABLE IF NOT EXISTS payments (
         receipt_id CHAR(32) PRIMARY KEY,
         student_id VARCHAR(16) NOT NULL,
         invoice_id CHAR(32) NOT NULL,
         amount_cents INT NOT NULL,
         card_last4 CHAR(4) NOT NULL,
         wrapped_token TEXT NOT NULL,
         signature CHAR(64) NOT NULL,
         created_at VARCHAR(30) NOT NULL,
         FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
         FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE CASCADE)""",
]


class MariaDBBackend:
    kind = "mariadb"

    def __init__(self):
        import pymysql

        self._pymysql = pymysql
        self._local = threading.local()
        self._ca = os.environ.get("STUDENTPAY_DB_CA") or str(HERE / "certs" / "ca.crt")
        with self._cursor() as c:
            for sql in SCHEMA:
                c.execute(sql)

    def _conn(self):
        conn = getattr(self._local, "conn", None)
        if conn is not None and conn.open:
            try:
                conn.ping()  # still alive?
            except self._pymysql.err.Error:
                conn = None
        if conn is None or not conn.open:
            conn = self._pymysql.connect(
                host=os.environ.get("STUDENTPAY_DB_HOST", "127.0.0.1"),
                port=int(os.environ.get("STUDENTPAY_DB_PORT", "3308")),
                user=os.environ.get("STUDENTPAY_DB_USER", "studentpay"),
                password=os.environ.get("STUDENTPAY_DB_PASSWORD", ""),
                database=os.environ.get("STUDENTPAY_DB_NAME", "studentpay"),
                charset="utf8mb4",
                autocommit=True,
                cursorclass=self._pymysql.cursors.DictCursor,
                # Encrypted connection; the server certificate must chain to our local CA and match the host.
                # (Keep it all in this dict: PyMySQL's separate ssl_verify_* arguments replace it and drop the CA.)
                ssl={"ca": self._ca, "check_hostname": True, "verify_mode": True},
            )
            self._local.conn = conn
        return conn

    def _cursor(self):
        return self._conn().cursor()

    def _one(self, sql, args=()):
        with self._cursor() as c:
            c.execute(sql, args)
            return c.fetchone()

    def _all(self, sql, args=()):
        with self._cursor() as c:
            c.execute(sql, args)
            return list(c.fetchall())

    def _run(self, sql, args=()):
        with self._cursor() as c:
            c.execute(sql, args)

    def wipe(self):
        for t in ("payments", "invoices", "students", "meta"):
            self._run(f"DELETE FROM {t}")

    def close(self):
        conn = getattr(self._local, "conn", None)
        if conn is not None and conn.open:
            conn.close()

    def get_meta(self, k):
        r = self._one("SELECT v FROM meta WHERE k = %s", (k,))
        return r["v"] if r else None

    def set_meta(self, k, v):
        self._run("REPLACE INTO meta (k, v) VALUES (%s, %s)", (k, v))

    def count_students(self):
        return int(self._one("SELECT COUNT(*) AS n FROM students")["n"])

    def insert_student(self, s):
        self._run(
            "INSERT INTO students (id, name, programme, password_hash) VALUES (%s, %s, %s, %s)",
            (s["id"], s["name"], s["programme"], s["password_hash"]),
        )

    def get_student(self, sid):
        return self._one("SELECT * FROM students WHERE id = %s", (sid,))

    def set_password_hash(self, sid, h):
        self._run("UPDATE students SET password_hash = %s WHERE id = %s", (h, sid))

    def insert_invoice(self, inv):
        self._run(
            "INSERT INTO invoices (id, student_id, description, amount_cents, due_date, status) VALUES (%s, %s, %s, %s, %s, %s)",
            (inv["id"], inv["student_id"], inv["description"], inv["amount_cents"], inv["due_date"], inv["status"]),
        )

    def get_invoice(self, iid):
        return self._one("SELECT * FROM invoices WHERE id = %s", (iid,))

    def list_invoices(self, sid):
        return self._all("SELECT * FROM invoices WHERE student_id = %s ORDER BY due_date", (sid,))

    def mark_paid(self, iid):
        self._run("UPDATE invoices SET status = 'paid' WHERE id = %s", (iid,))

    def insert_payment(self, p):
        self._run(
            "INSERT INTO payments (receipt_id, student_id, invoice_id, amount_cents, card_last4, wrapped_token, signature, created_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (p["receipt_id"], p["student_id"], p["invoice_id"], p["amount_cents"], p["card_last4"],
             p["wrapped_token"], p["signature"], p["created_at"]),
        )

    def list_payments(self, sid):
        return self._all("SELECT * FROM payments WHERE student_id = %s ORDER BY created_at DESC", (sid,))


# ---------------------------------------------------------------------------
# Public API used by app.py
# ---------------------------------------------------------------------------
_b: MemoryBackend | MariaDBBackend | None = None


def _seed(b):
    from crypto_utils import sign_receipt, wrap_token

    b.wipe()
    for s in SEED_STUDENTS:
        b.insert_student({"id": s["id"], "name": s["name"], "programme": s["programme"],
                          "password_hash": hash_password(s["password"])})
    for sid, desc, cents, due in _seed_invoices():
        inv_id = uuid.uuid4().hex
        overdue_and_paid = due < _day(0)  # older invoices were already paid
        b.insert_invoice({"id": inv_id, "student_id": sid, "description": desc, "amount_cents": cents,
                          "due_date": due, "status": "paid" if overdue_and_paid else "unpaid"})
        if overdue_and_paid:
            receipt_id = uuid.uuid4().hex
            b.insert_payment({
                "receipt_id": receipt_id, "student_id": sid, "invoice_id": inv_id, "amount_cents": cents,
                "card_last4": "4242", "wrapped_token": base64.b64encode(wrap_token("tok_test_seed")).decode(),
                "signature": sign_receipt(f"{receipt_id}:{sid}:{cents}"),
                "created_at": (datetime.now() - timedelta(days=12)).isoformat(timespec="seconds"),
            })
    b.set_meta("password_check", hash_password(PASSWORD_CHECK))


def init_store(reset: bool = False) -> str:
    global _b
    if _b is not None:
        return _b.kind
    _b = MemoryBackend() if os.environ.get("STUDENTPAY_DB", "mariadb") == "memory" else MariaDBBackend()
    if reset or _b.count_students() == 0:
        _seed(_b)
    else:
        # If the password scheme changed (e.g. after the MD5 -> Argon2 fix), old hashes can't be checked.
        # The data is fake, so re-seed with a clear warning instead of locking everyone out.
        stored = _b.get_meta("password_check")
        if not stored or not verify_password(PASSWORD_CHECK, stored):
            print("WARNING: stored password hashes use a different scheme. Re-seeding the demo data.")
            _seed(_b)
    return _b.kind


def close_store():
    global _b
    if _b is not None:
        _b.close()
    _b = None


def store_kind():
    return _b.kind if _b else None


def get_student(sid):
    return _b.get_student(sid)


def add_student(sid, name, programme, password):
    _b.insert_student({"id": sid, "name": name, "programme": programme, "password_hash": hash_password(password)})


def set_password(sid, password):
    _b.set_password_hash(sid, hash_password(password))


def list_invoices(sid):
    return _b.list_invoices(sid)


def get_invoice(iid):
    return _b.get_invoice(iid)


def record_payment(invoice, card_last4, wrapped_token: bytes, sign):
    receipt_id = uuid.uuid4().hex
    payment = {
        "receipt_id": receipt_id,
        "student_id": invoice["student_id"],
        "invoice_id": invoice["id"],
        "amount_cents": invoice["amount_cents"],
        "card_last4": card_last4,
        "wrapped_token": base64.b64encode(wrapped_token).decode(),
        "signature": sign(f"{receipt_id}:{invoice['student_id']}:{invoice['amount_cents']}"),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    _b.insert_payment(payment)
    _b.mark_paid(invoice["id"])
    return payment


def list_payments(sid):
    return _b.list_payments(sid)
