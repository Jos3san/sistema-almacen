# Image of the gateway: Caddy plus the built frontend (T-13, docs/06 D1.2).
# Build from the REPO ROOT, like every image:
#   docker build -f frontend/Dockerfile -t gateway:dev .

# ---- Stage 1: build — Node turns the React code into static files ----
FROM node:24.24.0-alpine AS build
WORKDIR /app

# 1) Dependencies only: cached until package-lock.json changes. npm ci installs
#    exactly the lock, like "uv sync --locked".
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

# 2) Code, then the production build (TypeScript check + minified files in dist/).
COPY frontend/ ./
RUN npm run build

# ---- Caddy, compiled here with patched libraries ----
# The official 2.11.9 binary was built with an older Go and older libraries that have
# known vulnerabilities (Trivy, T-20). The builder image brings a newer Go; --replace
# takes the fixed versions. XCADDY_SETCAP=0: we listen on 8080, no privileges needed.
# Remove this stage when an official Caddy release passes the scan by itself.
FROM caddy:2.11.9-builder-alpine AS caddy
RUN XCADDY_SETCAP=0 xcaddy build v2.11.9 \
    --replace golang.org/x/net=golang.org/x/net@v0.64.0 \
    --replace github.com/klauspost/compress=github.com/klauspost/compress@v1.20.2

# ---- Stage 2: runtime — only Caddy and the static files; Node does not travel ----
FROM caddy:2.11.9-alpine
# Security fixes of the Alpine packages the base image does not have yet (Trivy, T-20).
RUN apk upgrade --no-cache
COPY --from=caddy /usr/bin/caddy /usr/bin/caddy
COPY --from=build /app/dist /srv
