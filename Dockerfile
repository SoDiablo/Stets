# STETS demo image for Railway: one container that serves the API and the built React app.
#
# Stage 1 builds the frontend (node 24 -> frontend/dist).
# Stage 2 is the runtime (python slim): the backend, the built frontend in /app/static, and a
# start script that migrates the schema, loads the demo data and starts uvicorn.
#
# Local development is not affected by this file: docker-compose.yml still runs MySQL + Mailpit
# and the frontend runs on the Vite dev server.

# --- Stage 1: build the React app -----------------------------------------------------------------
FROM node:24-slim AS frontend

WORKDIR /build/frontend

# The lock file first, so the install layer is reused while only the sources change.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build


# --- Stage 2: runtime ---------------------------------------------------------------------------
FROM python:3.14-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    APP_FRONTEND_DIST=/app/static

WORKDIR /app

# The runtime needs the production dependencies only (requirements-dev.txt is not installed).
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# The application code and the start script.
COPY backend/ /app/
COPY --from=frontend /build/frontend/dist /app/static
COPY backend/scripts/start-demo.sh /app/scripts/start-demo.sh

RUN chmod +x /app/scripts/start-demo.sh \
    && useradd --create-home --shell /usr/sbin/nologin stets \
    && chown -R stets:stets /app

USER stets

EXPOSE 8000

CMD ["/app/scripts/start-demo.sh"]
