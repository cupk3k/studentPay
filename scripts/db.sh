#!/bin/sh
# Runs StudentPay's own MariaDB server from plain files (no Docker).
# Data lives in data/mysql (gitignored). Server settings: db/mariadb.cnf.
# Needs MariaDB installed:  macOS: brew install mariadb   Ubuntu/Debian: sudo apt install mariadb-server
#
#   sh scripts/db.sh init     first time: create the data folder, start, create database + user
#   sh scripts/db.sh start    start the server (localhost:3308, TLS required)
#   sh scripts/db.sh stop     stop it
#   sh scripts/db.sh status
set -eu

APP=studentpay
PW_VAR=STUDENTPAY_DB_PASSWORD
PORT="${STUDENTPAY_DB_PORT:-3308}"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DATA="$ROOT/data/mysql"
RUN="$ROOT/data/run"
SOCK="$RUN/mariadb.sock"
PID="$RUN/mariadb.pid"
LOG="$ROOT/data/mariadb.log"
ME="$(id -un)"

find_bin() {
  if command -v "$1" >/dev/null 2>&1; then command -v "$1"; return; fi
  for d in /usr/sbin /usr/local/sbin /opt/homebrew/sbin /usr/local/mysql/bin; do
    if [ -x "$d/$1" ]; then echo "$d/$1"; return; fi
  done
  echo "MariaDB not found ($1). Install it first: macOS 'brew install mariadb', Ubuntu 'sudo apt install mariadb-server'." >&2
  exit 1
}

running() { [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; }

start() {
  if running; then echo "$APP MariaDB already running on 127.0.0.1:$PORT"; return; fi
  if [ ! -d "$DATA/mysql" ]; then echo "No database yet. Run: sh scripts/db.sh init" >&2; exit 1; fi
  [ -f "$ROOT/certs/db.crt" ] || sh "$ROOT/scripts/setup.sh"
  mkdir -p "$RUN"
  nohup "$(find_bin mariadbd)" --defaults-file="$ROOT/db/mariadb.cnf" \
    --datadir="$DATA" --port="$PORT" --bind-address=127.0.0.1 \
    --socket="$SOCK" --pid-file="$PID" --log-error="$LOG" \
    --ssl-ca="$ROOT/certs/ca.crt" --ssl-cert="$ROOT/certs/db.crt" --ssl-key="$ROOT/certs/db.key" \
    >/dev/null 2>&1 &
  admin="$(find_bin mariadb-admin)"
  i=0
  until "$admin" --no-defaults --socket="$SOCK" -u "$ME" ping >/dev/null 2>&1; do
    i=$((i + 1))
    if [ "$i" -gt 60 ]; then echo "MariaDB did not start. See $LOG" >&2; exit 1; fi
    sleep 0.5
  done
  echo "$APP MariaDB running on 127.0.0.1:$PORT (TLS required)"
}

stop() {
  if ! running; then echo "$APP MariaDB is not running"; return; fi
  kill "$(cat "$PID")"
  i=0
  while running; do
    i=$((i + 1))
    if [ "$i" -gt 60 ]; then echo "MariaDB did not stop" >&2; exit 1; fi
    sleep 0.5
  done
  echo "$APP MariaDB stopped"
}

init() {
  sh "$ROOT/scripts/setup.sh"
  if [ ! -d "$DATA/mysql" ]; then
    mkdir -p "$DATA"
    # Admin access is only through the local socket, as the OS user running this script (no root password).
    "$(find_bin mariadb-install-db)" --no-defaults --datadir="$DATA" --user="$ME" \
      --auth-root-authentication-method=socket --skip-test-db >"$ROOT/data/install.log" 2>&1 \
      || { cat "$ROOT/data/install.log" >&2; exit 1; }
    echo "created $DATA"
  fi
  start
  pw="$(grep "^$PW_VAR=" "$ROOT/.env" | cut -d= -f2-)"
  "$(find_bin mariadb)" --no-defaults --socket="$SOCK" -u "$ME" <<SQL
CREATE DATABASE IF NOT EXISTS $APP CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS '$APP'@'127.0.0.1' IDENTIFIED BY '$pw' REQUIRE SSL;
CREATE USER IF NOT EXISTS '$APP'@'localhost' IDENTIFIED BY '$pw' REQUIRE SSL;
ALTER USER '$APP'@'127.0.0.1' IDENTIFIED BY '$pw' REQUIRE SSL;
ALTER USER '$APP'@'localhost' IDENTIFIED BY '$pw' REQUIRE SSL;
GRANT ALL PRIVILEGES ON $APP.* TO '$APP'@'127.0.0.1', '$APP'@'localhost';
SQL
  echo "database '$APP' and user '$APP' ready (password in .env)"
}

case "${1:-}" in
  init) init ;;
  start) start ;;
  stop) stop ;;
  status) if running; then echo "running (pid $(cat "$PID"), 127.0.0.1:$PORT)"; else echo "not running"; fi ;;
  *) echo "usage: sh scripts/db.sh init|start|stop|status" >&2; exit 1 ;;
esac
