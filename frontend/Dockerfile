# Image of the gateway: Caddy plus the built frontend (T-13, docs/06 D1.2).
# Build from the REPO ROOT, like every image:
#   docker build -f frontend/Dockerfile -t gateway:dev .

# ---- Stage 1: build — Node turns the React code into static files ----
FROM node:24.22.1-alpine AS build
WORKDIR /app

# 1) Dependencies only: cached until package-lock.json changes. npm ci installs
#    exactly the lock, like "uv sync --locked".
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

# 2) Code, then the production build (TypeScript check + minified files in dist/).
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: runtime — only Caddy and the static files; Node does not travel ----
FROM caddy:2.11.9-alpine
# Security fixes of the Alpine packages the base image does not have yet (Trivy, T-20).
RUN apk upgrade --no-cache
COPY --from=build /app/dist /srv
