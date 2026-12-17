# Nandiniae.de
Das hier ist eine kleine Webseite wo ich ein bisschen mit unterschiedlichen Technologien rumprobiere und mir mein Leben vereinfachen will. Gerade stehen das Grundgerüst und eine kleine Eventplanungsseite, die ich für meinen Geburtstag genutzt habe, um zu sehen, wer alles Zeit hat. Durch die WOL-Seite kann ich meine PC zu Hause starten.  
  
## Wie ist die Webseite technisch aufgebaut
### Überblick
```
   IPv4-Besucher                       IPv6-Besucher
        │ 80 / 443                          │
   ┌────▼──────────────┐                    │
   │ VPS: nginx stream │ (PROXY-Protocol)   │ 80 / 443 direkt
   └────┬──────────────┘                    │
        │ WireGuard → 8080 / 8443           │
        └───────────┬───────────────────────┘
        ┌───────────▼────────────┐
        │ web  (nginx + certbot) │  React-Build statisch, HTTPS-Termination, /api/* → 127.0.0.1:8000
        └───────────┬────────────┘
                    │
        ┌───────────▼────────────┐
        │ backend (FastAPI)      │  migriert die DB beim Start, sendet WOL-Pakete
        └───────────┬────────────┘
                    │
             deploy/data/db/nandiniae.db   (SQLite, lokaler Ordner)

        updater (docker:cli): sieht alle 5 min nach neuen Images und startet neu
```

Die Webseite basiert hauptsächlich auf einem FastAPI backend und einem nginx frontend welches das React Projekt ausliefert.  
### Frontend
React Vite TypeScript Projekt.\
Verbindung zum Backend durch TanStackQuery und axios, generiert durch orval.\
Design sowie die meisten assets wurden aus Minecraft genommen.

### Backend
FastAPI mit Pydantic Modellen zur Komunikation, SQLAlchemy ORM Modelle und SQLite Datenbank, sowie alembic für DB Migrationen. \
Zur Authentifizierung gibt es zwei Möglichkeiten. Es gibt einen Admin Account, der durch GitHub OAuth SSO Service authentifiziert wird. Gäste im Event Service werden nur durch eine einzigartige Passphrase identifiziert und authentifiziert. Diese ist gehasht in der DB gespeichert. Dieser Login Endpoint ist in nginx durch Ratlimiting gedrosselt. Der Login von Gästen wird in der SessionMiddleware mit eine auf dem Server generiertem Secret gespeichert.

### Deployment
Frontend und backend laufen beide in Docker containern auf einer VM, in einem Netz, das keine öffentliche IPv4 Adresse hat, deswegen braucht es ein VPS der IPv4 Traffic weiterleitet. Eine andere Möglichkeit wäre der Cloudflare Proxy Mode, aber der VPS wird schon für Minecraft Traffic Weiterleitung gebraucht.\
Mehr in DEPLOYMENT.md 

## KI Erklärung
Dieses Project wurde mithilfe von Claude Opus 5.5 entwickelt, und hat circa ein Viertel eines Wochenlimits verbraucht.\
Alle Architektur Entscheidungen wurden von mir getroffen.\
Das Backend wurde erst mit grundlegenden Funktionen durch mich erstellt, dann hat Claude einmal drübergschaut und Bugs repariert, sowie weiterführende Funktionen implementiert. Alle Tests wurden KI generiert.\
Im frontend hat Claude mehr mitgeholfen. Dort wurden zwar auch das gesamte Desing, die Architektur und die Assets von mir bereitgestellt, der React und CSS Code wurde aber überwiegend von Opus generiert.

