"""In-memory data store. Seeded at startup by calling the crypto helpers,
so after a fix the data is re-created with the new crypto (no stored MD5 hashes survive)."""

from crypto_utils import hash_password

students: dict[str, str] = {}  # student_id -> password hash
sessions: dict[str, str] = {}  # session id -> student_id
payments: list[dict] = []  # {receipt_id, student_id, amount, wrapped_token, signature}


def seed() -> None:
    students.clear()
    sessions.clear()
    payments.clear()
    # Fake students. S1001 uses a deliberately common password for the fix-checker attack test.
    students["S1001"] = hash_password("password123")
    students["S1002"] = hash_password("correct-horse-battery")
