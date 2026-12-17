# --- Stage 1: React-App bauen (immer auf der Build-Plattform, das Ergebnis ist statisch) ---
FROM --platform=$BUILDPLATFORM node:26-slim AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# --- Stage 2: nginx mit certbot ---
FROM nginx:1-alpine
RUN apk add --no-cache certbot openssl

COPY docker/nginx.conf.template /etc/nginx/nandiniae.conf.template
COPY docker/security-headers.conf /etc/nginx/security-headers.conf
COPY docker/40-letsencrypt.sh /docker-entrypoint.d/40-letsencrypt.sh
COPY docker/certbot-loop.sh /usr/local/bin/certbot-loop.sh
RUN chmod +x /docker-entrypoint.d/40-letsencrypt.sh /usr/local/bin/certbot-loop.sh \
    && rm -f /etc/nginx/conf.d/default.conf \
    && mkdir -p /var/www/certbot

COPY --from=build /src/dist /usr/share/nginx/html
