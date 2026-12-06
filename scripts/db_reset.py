"""Wipe the StudentPay database and load the fake demo data again. Run before a demo take:
    .venv/bin/python scripts/db_reset.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

import store  # noqa: E402

kind = store.init_store(reset=True)
store.close_store()
print(f"StudentPay {kind} database reset to the demo data.")
