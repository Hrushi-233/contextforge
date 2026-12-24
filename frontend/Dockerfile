# ContextForge frontend image — build from the REPOSITORY ROOT:
#   docker build -f frontend/Dockerfile -t contextforge-web .
#
# Stage 1 compiles the Vite/React app, stage 2 serves it with nginx and
# proxies /api to the backend (API_PROXY_PASS).

# ---------------------------------------------------------------- stage 1
FROM node:24-alpine AS build

WORKDIR /src

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# ---------------------------------------------------------------- stage 2
FROM nginx:1.27-alpine AS runtime

# Default for docker-compose; override with API_PROXY_PASS in other environments.
ENV API_PROXY_PASS=http://backend:8000

COPY frontend/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /src/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
