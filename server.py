"""Start StudentPay on https://localhost:4101 (STUDENTPAY_HTTP=1 for plain HTTP, debug only)."""

import os
import sys
from pathlib import Path

from app import create_app  # loads .env first
from crypto_utils import tls_server_context

HERE = Path(__file__).resolve().parent
port = int(os.environ.get("PORT", "4101"))
app = create_app()

if os.environ.get("STUDENTPAY_HTTP") == "1":
    print(f"StudentPay (HTTP, debug only) on http://localhost:{port}")
    app.run(host="127.0.0.1", port=port, threaded=True)
else:
    certs = Path(os.environ.get("STUDENTPAY_CERT_DIR", HERE / "certs"))
    if not (certs / "server.crt").exists():
        sys.exit(f"No TLS certificate in {certs}. Run: sh scripts/setup.sh")
    ctx = tls_server_context(str(certs / "server.crt"), str(certs / "server.key"))
    print(f"StudentPay on https://localhost:{port}")
    app.run(host="127.0.0.1", port=port, ssl_context=ctx, threaded=True)
