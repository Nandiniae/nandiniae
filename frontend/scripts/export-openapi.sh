#!/usr/bin/env bash
# Exportiert die OpenAPI-Spec direkt aus der FastAPI-App nach frontend/openapi.json
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT/backend"
set -a; . ./.env; set +a
"$ROOT/venv/bin/python" -c "import json; from app.main import app; print(json.dumps(app.openapi(), indent=2))" > "$ROOT/frontend/openapi.json"
echo "openapi.json aktualisiert"
