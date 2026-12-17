FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini migrate.py docker-entrypoint.sh ./
COPY migrations ./migrations
COPY app ./app

# Unprivilegierter User; die Datenbank liegt im Volume /data
RUN useradd --uid 1001 --no-create-home app \
    && mkdir /data && chown app /data
USER app

ENV DATABASE_URL=sqlite:////data/nandiniae.db \
    BIND_HOST=127.0.0.1 \
    BIND_PORT=8000

ENTRYPOINT ["./docker-entrypoint.sh"]
