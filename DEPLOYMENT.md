# Deployment

## Überblick

```
   IPv4-Besucher                       IPv6-Besucher
        │ 80 / 443                          │
   ┌────▼──────────────┐                    │
   │ VPS: nginx stream │ (PROXY-Protocol)   │ 80 / 443 direkt
   └────┬──────────────┘                    │
        │ WireGuard → 8080 / 8443           │
        └───────────┬───────────────────────┘
        ┌───────────▼────────────┐
        │ web  (nginx + certbot) │  React-Build statisch, HTTPS-Termination,
        │                        │  /api/* → 127.0.0.1:8000
        └───────────┬────────────┘
                    │
        ┌───────────▼────────────┐
        │ backend (FastAPI)      │  migriert die DB beim Start, sendet WOL-Pakete
        └───────────┬────────────┘
                    │
             deploy/data/db/nandiniae.db   (SQLite, lokaler Ordner)

        updater (docker:cli): sieht alle 5 min nach neuen Images und startet neu
```

| Datei | Zweck |
|---|---|
| `backend/Dockerfile` | Python-Image mit der API. Beim Start läuft `migrate.py` und danach `uvicorn` |
| `backend/migrate.py` | `alembic upgrade head`. Steht eine Migration an, wird vorher ein Backup nach `data/db/backups/` geschrieben |
| `frontend/Dockerfile` | Baut die React-App und packt sie in ein nginx-Image mit certbot |
| `frontend/docker/` | nginx-Config (inkl. Rate-Limit für den Passphrase-Login) und Let's-Encrypt-Skripte |
| `deploy/docker-compose.yml` | Die laufende Installation auf dem Server |
| `deploy/.env.example` | Vorlage für Secrets und Einstellungen |
| `.github/workflows/deploy.yml` | Tests, danach Images bauen und nach `ghcr.io` pushen |

**Der Ablauf:** Du pushst auf `main`/`master`. Die GitHub Action testet und baut dann
`ghcr.io/<user>/<repo>/backend` und `…/web` (Tags `latest` und Commit-SHA). Der `updater`
auf dem Server holt die neuen Images innerhalb von 5 Minuten und startet die Container neu.
Datenbank-Migrationen laufen beim Start des Backends automatisch.

### Warum `network_mode: host`?

Wake-on-LAN schickt einen UDP-Broadcast ins LAN. Aus einem normalen Docker-Bridge-Netz kommt
der nicht im LAN an. Deshalb laufen `backend` und `web` im Host-Netz:

- Das Backend lauscht nur auf `127.0.0.1:8000`, ist also von außen nicht erreichbar.
- nginx lauscht direkt auf den Ports 80/443 (direkt, IPv6 und LAN) und 8080/8443 (vom VPS) des Servers.

Das setzt voraus, dass der Server **im selben LAN wie der Rechner steht, der geweckt werden soll**.
Host-Netz funktioniert nur unter Linux, nicht mit Docker Desktop.

---

## Einmalige Einrichtung

### 1. GitHub

1. Repo auf GitHub anlegen und pushen:
   ```bash
   git remote add origin git@github.com:<user>/nandiniae.git
   ```
   ```bash
   git push -u origin master
   ```
2. Die Action **Build & Publish** läuft automatisch, Status unter *Actions*.
3. Nach dem ersten Lauf liegen die Pakete `backend` und `web` unter *Profil → Packages*.
   Bei einem privaten Repo sind sie ebenfalls privat. Wie der Server sie lesen darf, steht in Schritt 3.
4. Server-Architektur prüfen: Die Action baut standardmäßig für `amd64` **und** `arm64`
   (Raspberry Pi). Brauchst du nur eine, `PLATFORMS` in `.github/workflows/deploy.yml`
   kürzen, dann ist der Build schneller.

### 2. GitHub-OAuth-App für den Admin-Login

*GitHub → Settings → Developer settings → OAuth Apps* (für Produktion eine eigene App neben der Dev-App):

- Homepage URL: `https://nandiniae.de`
- Authorization callback URL: `https://nandiniae.de/api/auth/callback`

Client-ID und Secret kommen in die `.env` (Schritt 4).

### 3. Server vorbereiten

Voraussetzungen: Linux, Docker mit Compose-Plugin, erreichbar wie in
[Erreichbarkeit über den VPS](#erreichbarkeit-über-den-vps) beschrieben. Dein User muss in der
Gruppe `docker` sein (`sudo usermod -aG docker $USER`, danach neu einloggen), damit `docker` ohne
`sudo` läuft. Mit `sudo` würde `docker login` die Zugangsdaten bei root ablegen, und die Compose
fände sie nicht.

Der Server bekommt zwei getrennte Zugänge, die beide **nur lesen** dürfen:

| Wofür | Zugang | Darf |
|---|---|---|
| Repo-Dateien (`git pull`) | Deploy-Key | nur dieses eine Repo lesen |
| Container-Images (ghcr.io) | Token mit nur `read:packages` | Images lesen, sonst nichts |

#### 3a. Repo per Deploy-Key klonen

Ein Deploy-Key ist ein SSH-Schlüssel, der an genau ein Repo gebunden ist. Er gibt keinen Zugriff
auf andere Repos oder deinen Account. Auf dem Server:

```bash
ssh-keygen -t ed25519 -N "" -C "nandiniae-server" -f ~/.ssh/nandiniae_deploy
```
```bash
cat ~/.ssh/nandiniae_deploy.pub
```

Den öffentlichen Schlüssel auf GitHub eintragen: *Repo → Settings → Deploy keys → Add deploy key*.
**„Allow write access“ nicht anhaken.**

Damit git diesen Schlüssel nur für dieses Repo verwendet, in `~/.ssh/config` eintragen:

```
Host github-nandiniae
    HostName github.com
    User git
    IdentityFile ~/.ssh/nandiniae_deploy
    IdentitiesOnly yes
```

```bash
git clone git@github-nandiniae:<user>/nandiniae.git ~/nandiniae
```

Das Repo kann irgendwo liegen, z. B. wie hier im Home-Verzeichnis. Die Installation läuft im
Unterordner `deploy/`. `.env` und `data/` sind dort per `.gitignore` ausgeschlossen, ein `git pull`
fasst sie also nie an. **Alle `docker compose`-Befehle immer aus `~/nandiniae/deploy` heraus
aufrufen**, denn der Updater hängt diesen Ordner unter demselben Pfad ein.

```bash
cd ~/nandiniae/deploy && cp .env.example .env
```

Datenordner anlegen. Das Backend läuft als User mit UID 1001 und muss in den DB-Ordner schreiben können:

```bash
mkdir -p data/db data/letsencrypt && sudo chown 1001:1001 data/db
```

#### 3b. Lesezugriff auf die Images

Für die Container-Registry von GitHub (ghcr.io) gehen nur **klassische** Tokens. Fine-grained Tokens
und Deploy-Keys funktionieren dort nicht. Der kleinste mögliche Umfang ist der Scope `read:packages`.

*GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate new token*:

- Note: `nandiniae-server`
- Expiration: nach Geschmack. Läuft das Token ab, kann der Updater keine neuen Images mehr ziehen,
  die laufenden Container laufen aber weiter.
- Scopes: **nur `read:packages`**, sonst nichts anhaken

Auf dem Server einloggen, **bevor** du zum ersten Mal `docker compose up` aufrufst:

```bash
read -rs TOKEN && echo "$TOKEN" | docker login ghcr.io -u <github-user> --password-stdin; unset TOKEN
```

(`read -rs` liest das Token ein, ohne es anzuzeigen oder in die Shell-History zu schreiben.)

`docker login` legt die Zugangsdaten in `~/.docker/config.json` ab. Der `updater` ist ein eigener
Container, dessen Docker-CLI als root läuft und deshalb in `/root/.docker/config.json` sucht. Die
Compose hängt deine Datei genau dort ein (nur lesend). Fehlt die Datei beim ersten `up`, legt Docker
an ihrer Stelle einen leeren Ordner an. Dann den Ordner löschen und `docker login` wiederholen.
Steht in der `config.json` ein `credsStore`, liegen die Zugangsdaten nicht in der Datei, und das klappt
so nicht. Auf einem Server ohne Desktop ist das normalerweise nicht der Fall.

**Einschränkung:** `read:packages` gilt für alle Pakete, die dein Account lesen kann, nicht nur für
dieses Repo. Solange es nur deine eigenen sind, ist das in der Praxis egal. Wer es noch enger will,
legt einen zweiten GitHub-Account als Maschinen-Account an (GitHub erlaubt einen pro Person). Den
lädt man nur bei den beiden Paketen ein (*Package settings → Manage access → Read*) und erstellt das
Token mit diesem Account. Er sieht dann ausschließlich diese zwei Images.

### 4. `.env` ausfüllen

```bash
nano .env && chmod 600 .env
```

- `IMAGE_PREFIX`: `ghcr.io/<github-user>/nandiniae`, **kleingeschrieben**
- `DOMAINS` / `PRIMARY_DOMAIN`: `PRIMARY_DOMAIN` muss die erste Domain aus `DOMAINS` sein
- `LETSENCRYPT_EMAIL`: für Ablauf-Warnungen
- `SESSION_SECRET`: `openssl rand -hex 32`, **nicht** den Dev-Wert verwenden
- `ADMIN_GITHUB_ID`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`: aus Schritt 2
- `TRUSTED_PROXY`: LAN-IP der WireGuard-Proxy-VM (`192.168.178.221`). Nur Verbindungen von dieser
  Adresse dürfen per PROXY-Protocol eine Client-IP mitschicken.
- `WOL_MAC` / `WOL_BROADCAST`: MAC des Zielrechners. `255.255.255.255` funktioniert im Host-Netz.
  Bei mehreren Netzwerkkarten ggf. die Subnetz-Broadcast-Adresse eintragen, z. B. `192.168.178.255`.

Tipp: Zuerst mit `LETSENCRYPT_STAGING=1` starten. Damit läuft man nicht ins Let's-Encrypt-Rate-Limit,
falls DNS oder Ports noch nicht stimmen (siehe unten).

### 5. Starten

**Immer aus `~/nandiniae/deploy` heraus**, denn der Updater hängt den aktuellen Ordner unter demselben Pfad ein:

```bash
cd ~/nandiniae/deploy && docker compose up -d
```

```bash
docker compose logs -f
```

Was passiert:

1. Das Backend legt `data/db/nandiniae.db` an und migriert sie.
2. nginx startet zuerst mit einem selbstsignierten Platzhalter-Zertifikat.
3. certbot holt per HTTP-01-Challenge das echte Zertifikat und lädt nginx neu.
   Im Log steht dann `certbot-loop: Zertifikat ausgestellt`.
4. Danach prüft certbot alle 12 h, ob das Zertifikat erneuert werden muss.

Schlägt die Ausstellung fehl (DNS, Portweiterleitung), bleibt der Platzhalter aktiv und
certbot versucht es nach einer Stunde erneut. Sofort neu versuchen: `docker compose restart web`.

**Von Staging auf echte Zertifikate umstellen:** `LETSENCRYPT_STAGING=0` setzen, dann:

```bash
docker compose down web && rm -rf data/letsencrypt/* && docker compose up -d
```

(Dasselbe gilt, wenn sich `DOMAINS` ändert.)

### 6. Bestehende Daten übernehmen (optional)

Soll eine vorhandene Datenbank mit, Container stoppen und die Datei nach `data/db/nandiniae.db`
kopieren. Sie muss eine Alembic-Revision aus `backend/migrations/versions/` tragen.
Die lokale `dev.db` passt nicht, weil ihre Revision `5944199de5c5` nicht mehr im Repo liegt.
Am einfachsten startest du in Produktion mit einer leeren DB.

---

## Erreichbarkeit über den VPS

Der Server hat keine öffentliche IPv4-Adresse. Deshalb läuft IPv4 über den VPS und den
WireGuard-Tunnel, IPv6 geht direkt auf den Server.

| Rechner | Adresse | Rolle |
|---|---|---|
| VPS | öffentliche IPv4, WireGuard `10.0.0.1` | nimmt IPv4 auf 80/443 an |
| Proxy-VM | `192.168.178.221`, WireGuard `10.0.0.2` | WireGuard-Gegenstelle im Heimnetz, leitet mit `MASQUERADE` ins LAN weiter |
| Webserver | `192.168.178.231` | dieses Compose-Setup |

```
Client ─IPv4─▶ VPS:443 ─(WireGuard)─▶ Proxy-VM ─(NAT)─▶ Webserver:8443
Client ─IPv6─────────────────────────────────────────▶ Webserver:443
```

**Warum nicht einfach per `iptables` DNAT wie beim Minecraft-Port?** Wegen der `MASQUERADE`-Regeln
(auf dem VPS und auf der Proxy-VM) käme bei nginx jede IPv4-Verbindung mit derselben
Absenderadresse an, nämlich `192.168.178.221`. Dann würde das
Rate-Limit beim Login alle IPv4-Besucher gemeinsam drosseln, und in den Logs stünde nur der VPS.
Deshalb leitet ein nginx auf dem VPS die TCP-Verbindungen weiter und
stellt einen **PROXY-Protocol-Header** mit der echten Client-IP voran. TLS bleibt Ende-zu-Ende:
Der VPS sieht nur verschlüsselte Daten, Zertifikat und Schlüssel liegen nur auf dem Webserver.
Dass die Proxy-VM die Absenderadresse umschreibt, stört nicht: Die echte IP steht im Header, und die
Antworten finden durch das NAT automatisch über die VM und den Tunnel zurück.

### Auf dem VPS

Die WireGuard-Config bleibt wie sie ist. Für 80/443 kommen **keine** neuen iptables-Regeln dazu.
Schon erfüllt: Peer `client1` (die Proxy-VM) hat `192.168.178.0/24` in `AllowedIPs`, also findet
der VPS den Webserver durch den Tunnel.

```bash
sudo apt install nginx libnginx-mod-stream && sudo rm -f /etc/nginx/sites-enabled/default
```

`/etc/nginx/stream.conf` anlegen:

```nginx
stream {
    server {
        listen 80;
        proxy_pass 192.168.178.231:8080;
        proxy_protocol on;
    }
    server {
        listen 443;
        proxy_pass 192.168.178.231:8443;
        proxy_protocol on;
    }
}
```

Am Ende von `/etc/nginx/nginx.conf` (außerhalb des `http { }`-Blocks) einbinden und neu laden:

```bash
echo 'include /etc/nginx/stream.conf;' | sudo tee -a /etc/nginx/nginx.conf && sudo nginx -t && sudo systemctl reload nginx
```

Falls auf dem VPS eine Firewall läuft (ufw, Provider-Firewall): TCP 80 und 443 freigeben.

### Im Heimnetz

- **Proxy-VM:** Die WireGuard-Config bleibt wie sie ist. `FORWARD -i wg0 ACCEPT` und `MASQUERADE`
  auf `ens18` reichen aus, Minecraft nutzt denselben Weg.
- **Webserver:** Er muss `8080` und `8443` von der Proxy-VM annehmen. Läuft dort eine Firewall:
  ```bash
  sudo ufw allow from 192.168.178.221 to any port 8080,8443 proto tcp && sudo ufw allow 80,443/tcp
  ```
  `8080`/`8443` **nicht** im Router freigeben, sie sind nur für den Weg über den VPS gedacht.
- **Fritzbox (IPv6):** Für den Webserver (`192.168.178.231`) die Ports 80 und 443 freigeben
  (*Internet → Freigaben → Portfreigaben*, IPv6 aktivieren).

### DNS

| Eintrag | Ziel |
|---|---|
| `A` für alle Domains aus `DOMAINS` | öffentliche IPv4 des VPS |
| `AAAA` für alle Domains aus `DOMAINS` | globale IPv6 des Webservers `.231` (nicht die der Fritzbox oder der Proxy-VM) |

Ändert sich das IPv6-Präfix vom Provider regelmäßig, muss der AAAA-Eintrag per DynDNS
aktualisiert werden. Alternativ lässt du den AAAA-Eintrag weg, dann läuft alles über den VPS.
Wichtig: Gibt es einen AAAA-Eintrag, prüft Let's Encrypt bevorzugt über IPv6. Beide Wege müssen also funktionieren.

Testen (von außerhalb des Heimnetzes, z. B. vom VPS aus):

```bash
curl -4 -I http://nandiniae.de/.well-known/acme-challenge/test
```
```bash
curl -6 -I http://nandiniae.de/.well-known/acme-challenge/test
```

Beides sollte `404` von nginx liefern, nicht Timeout oder Connection refused.

---

## Alltag

| Was | Befehl (in `~/nandiniae/deploy`) |
|---|---|
| Neue Version ausrollen | einfach pushen, nach ≤ 5 min ist sie live |
| Sofort aktualisieren | `docker compose pull && docker compose up -d` |
| Compose-Datei geändert | `git pull && docker compose up -d` |
| Logs | `docker compose logs -f backend` / `web` / `updater` |
| Status | `docker compose ps` |
| Auf bestimmte Version festnageln | `IMAGE_TAG=<commit-sha>` in `.env`, dann `docker compose up -d` |
| Zurück auf automatisch | `IMAGE_TAG=latest` |

Rollback: In `.env` den SHA des letzten guten Commits eintragen. Hat die neue Version die DB
migriert, zusätzlich das passende Backup aus `data/db/backups/` zurückkopieren (Backend vorher stoppen).

### Datenbank-Änderungen

Bei Änderungen an `models.py` lokal eine Migration erzeugen und mit committen:

```bash
cd backend && set -a && . ./.env && set +a && ../venv/bin/alembic revision --autogenerate -m "beschreibung"
```

`tests/test_migrations.py` schlägt fehl, wenn das vergessen wurde, und damit auch die Action.
Ohne grüne Tests wird kein Image gebaut.

### Backups

Alles, was nicht im Repo liegt, steckt in `~/nandiniae/deploy`: `.env`, `data/db` und `data/letsencrypt`.
Für eine konsistente Kopie der SQLite-DB im laufenden Betrieb:

```bash
docker compose exec backend python -c "import sqlite3; s=sqlite3.connect('/data/nandiniae.db'); d=sqlite3.connect('/data/manual-backup.db'); s.backup(d)"
```

Vor jeder Migration legt das Backend automatisch ein Backup in `data/db/backups/` an (die letzten 10 bleiben).

---

## Fehlersuche

- **Zertifikat wird nicht ausgestellt**: `docker compose logs web`. Häufigste Ursachen: Der DNS-Eintrag
  zeigt nicht auf den Server, Port 80 ist nicht weitergeleitet, oder eine Domain aus `DOMAINS` hat
  keinen DNS-Eintrag.
- **Login liefert 429**: Das Rate-Limit greift (5 Versuche pro Minute und IP, bis zu 10 am Stück,
  60 pro Minute insgesamt). Werte in `frontend/docker/nginx.conf.template` anpassen. Trifft es alle
  gleichzeitig, kommt die echte Client-IP nicht an. Dann prüfen, ob der VPS auf 8080/8443 weiterleitet
  (nicht auf 80/443) und ob `TRUSTED_PROXY` stimmt.
- **`permission denied` / `unable to open database file`**: `sudo chown 1001:1001 data/db`
- **Admin-Login schlägt fehl** (`mismatching_state`): Die Seite muss per HTTPS mit echtem Zertifikat
  laufen, weil das Session-Cookie `Secure` ist. Außerdem muss die Callback-URL der OAuth-App exakt passen.
- **Updater zieht nichts / `unauthorized`**: `docker compose logs updater`. Meist ist das Token
  abgelaufen, oder der Login fehlt. Dann `docker login` wiederholen (Schritt 3b) und
  `docker compose restart updater`.
- **WOL kommt nicht an**: Steht der Server im selben LAN? Ist WOL im BIOS/Netzwerkkarte aktiviert?
  Ggf. `WOL_BROADCAST` auf die Subnetz-Broadcast-Adresse setzen.

## Lokal testen

```bash
docker build -t nandiniae/backend backend && docker build -t nandiniae/web frontend
```
