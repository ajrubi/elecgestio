# --- Build -------------------------------------------------------------------
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# --- Serve: nginx oficial 1.30.7 sense root, port 8080 ----------------------------
# Versió fixada (correccions de seguretat d'HTTP/2 del 18/11/2026). Imatge oficial perquè la
# variant nginx-unprivileged:1.30.7 encara no està publicada. Es fa servir sense root com aquella:
# configuració principal pròpia (pid i temporals a /tmp) i USER 101 (usuari nginx de la imatge).
FROM nginx:1.30.7-alpine
# Pegats de seguretat de la base Alpine (porta de Trivy). Fora el lloc per defecte i l'script que
# reescriu default.conf per a IPv6 (amb el sistema de fitxers de només lectura no hi pot escriure).
RUN apk upgrade --no-cache \
 && rm -f /etc/nginx/conf.d/default.conf /docker-entrypoint.d/10-listen-on-ipv6-by-default.sh
COPY nginx-main.conf /etc/nginx/nginx.conf
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
USER 101
