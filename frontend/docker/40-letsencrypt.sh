#!/bin/sh
# Läuft vor dem nginx-Start (docker-entrypoint.d):
#  1. rendert die nginx-Config
#  2. legt ein selbstsigniertes Platzhalter-Zertifikat an, falls noch keins da ist,
#     damit nginx überhaupt starten kann
#  3. startet im Hintergrund die certbot-Schleife (Erstausstellung + Erneuerung)
set -eu

: "${DOMAINS:?DOMAINS muss gesetzt sein, z. B. \"nandiniae.de www.nandiniae.de\"}"
PRIMARY_DOMAIN="${DOMAINS%% *}"
SERVER_NAMES="$DOMAINS"
BACKEND_ADDR="${BACKEND_ADDR:-127.0.0.1:8000}"
TRUSTED_PROXY="${TRUSTED_PROXY:-192.168.178.221}"
export PRIMARY_DOMAIN SERVER_NAMES BACKEND_ADDR TRUSTED_PROXY

envsubst '${SERVER_NAMES} ${PRIMARY_DOMAIN} ${BACKEND_ADDR} ${TRUSTED_PROXY}' \
    < /etc/nginx/nandiniae.conf.template > /etc/nginx/conf.d/nandiniae.conf

LIVE="/etc/letsencrypt/live/$PRIMARY_DOMAIN"
if [ ! -f "$LIVE/fullchain.pem" ]; then
    echo "40-letsencrypt: kein Zertifikat gefunden, erzeuge Platzhalter"
    mkdir -p "$LIVE"
    openssl req -x509 -nodes -newkey rsa:2048 -days 1 \
        -keyout "$LIVE/privkey.pem" -out "$LIVE/fullchain.pem" \
        -subj "/CN=$PRIMARY_DOMAIN" 2>/dev/null
fi

nohup /usr/local/bin/certbot-loop.sh > /proc/1/fd/1 2> /proc/1/fd/2 &
