#!/bin/sh
# One-time local setup (safe to re-run; keeps what already exists):
#   - a small local CA, plus RSA-2048 certificates for the web app and for MariaDB
#     (RSA-2048 is a quantum-vulnerable signature on purpose: the scanner reports it)
#   - .env with a random database password
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CERTS="$ROOT/certs"
mkdir -p "$CERTS"
cd "$CERTS"

if [ ! -f ca.crt ]; then
  openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 3650 \
    -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -keyout ca.key -out ca.crt -subj "/O=StudentPay (sample app)/CN=StudentPay Local CA" 2>/dev/null
  echo "created certs/ca.crt (local CA)"
fi

issue() {
  name="$1"; cn="$2"; sans="$3"
  if [ -f "$name.crt" ]; then return; fi
  openssl req -newkey rsa:2048 -nodes -sha256 -keyout "$name.key" -out "$name.csr" \
    -subj "/O=StudentPay (sample app)/CN=$cn" 2>/dev/null
  printf 'subjectAltName=%s\nextendedKeyUsage=serverAuth\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n' "$sans" > "$name.ext"
  openssl x509 -req -in "$name.csr" -CA ca.crt -CAkey ca.key -CAcreateserial \
    -days 365 -sha256 -extfile "$name.ext" -out "$name.crt" 2>/dev/null
  rm -f "$name.csr" "$name.ext"
  echo "created certs/$name.crt (RSA-2048, signed by the local CA)"
}

issue server localhost "DNS:localhost,DNS:studentpay,IP:127.0.0.1"
issue db studentpay-db "DNS:localhost,DNS:db,DNS:studentpay-db,IP:127.0.0.1"
# MariaDB runs as its own user inside the container and must be able to read its key.
# These are local demo keys; certs/ is gitignored.
chmod 644 db.key db.crt ca.crt

ENV="$ROOT/.env"
touch "$ENV"
if ! grep -q '^STUDENTPAY_DB_PASSWORD=' "$ENV"; then
  {
    echo "# Created by scripts/setup.sh (local demo only)"
    echo "STUDENTPAY_DB_PASSWORD=$(openssl rand -hex 16)"
    echo "STUDENTPAY_DB_ROOT_PASSWORD=$(openssl rand -hex 16)"
  } >> "$ENV"
  echo "created .env with random database passwords"
fi

# Receipt signing key (HMAC), so receipts still verify after a restart.
if ! grep -q '^STUDENTPAY_RECEIPT_KEY=' "$ENV"; then
  echo "STUDENTPAY_RECEIPT_KEY=$(openssl rand -hex 32)" >> "$ENV"
fi
