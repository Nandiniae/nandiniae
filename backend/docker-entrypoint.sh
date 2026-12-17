#!/bin/sh
# Migriert die Datenbank (mit Backup, falls nötig) und startet danach die API.
set -e

python migrate.py

exec uvicorn app.main:app \
    --host "$BIND_HOST" \
    --port "$BIND_PORT" \
    --proxy-headers \
    --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}"
