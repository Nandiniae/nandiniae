#!/bin/sh
# Holt das Let's-Encrypt-Zertifikat (falls noch nicht vorhanden) und erneuert es danach regelmäßig.
# Nach jeder Änderung wird nginx neu geladen.
set -u

PRIMARY_DOMAIN="${DOMAINS%% *}"
LIVE="/etc/letsencrypt/live/$PRIMARY_DOMAIN"
RENEWAL_CONF="/etc/letsencrypt/renewal/$PRIMARY_DOMAIN.conf"
WEBROOT=/var/www/certbot

log() { echo "certbot-loop: $*"; }

# Warten, bis nginx läuft (Port 80 muss für die Challenge erreichbar sein)
until [ -f /var/run/nginx.pid ]; do sleep 1; done
sleep 2

issue() {
    domain_args=""
    for d in $DOMAINS; do domain_args="$domain_args -d $d"; done

    staging=""
    [ "${LETSENCRYPT_STAGING:-0}" = "1" ] && staging="--staging"

    if [ -n "${LETSENCRYPT_EMAIL:-}" ]; then
        email_args="--email $LETSENCRYPT_EMAIL"
    else
        email_args="--register-unsafely-without-email"
    fi

    # Platzhalter beiseite legen, certbot will den live-Ordner selbst anlegen
    rm -rf "$LIVE.placeholder"
    mv "$LIVE" "$LIVE.placeholder"

    # shellcheck disable=SC2086
    if certbot certonly --webroot -w "$WEBROOT" --cert-name "$PRIMARY_DOMAIN" \
        $domain_args $email_args $staging \
        --agree-tos --non-interactive --keep-until-expiring; then
        rm -rf "$LIVE.placeholder"
        log "Zertifikat ausgestellt, lade nginx neu"
        nginx -s reload
        return 0
    fi

    log "Ausstellung fehlgeschlagen, behalte Platzhalter"
    rm -rf "$LIVE"
    mv "$LIVE.placeholder" "$LIVE"
    return 1
}

while [ ! -f "$RENEWAL_CONF" ]; do
    if issue; then break; fi
    log "neuer Versuch in 1 Stunde (DNS/Port 80 prüfen!)"
    sleep 3600
done

while :; do
    sleep 43200 # 12 h
    certbot renew --non-interactive --deploy-hook "nginx -s reload" || log "Erneuerung fehlgeschlagen"
done
