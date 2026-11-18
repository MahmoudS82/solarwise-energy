FROM node:22-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt \
    && useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data/local \
    && chown appuser:appuser /app/data/local
COPY backend/app/ backend/app/
COPY data/raw/ data/raw/
COPY --from=frontend /build/frontend/dist/ frontend/dist/
USER appuser
EXPOSE 8000
# One process owns the demo lifecycle and SQLite; no multiple workers.
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port \"${PORT:-8000}\""]
