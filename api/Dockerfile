# Contexto de build: la raíz del repo (ver docker-compose.yml)

# --- Etapa 1: compilar el frontend -----------------------------------------
FROM node:22-alpine AS front
WORKDIR /front
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Etapa 2: la API, con el frontend como estáticos -----------------------
FROM python:3.12-slim

WORKDIR /srv/api
ENV PYTHONPATH=/srv/api

COPY api/pyproject.toml ./
RUN pip install --no-cache-dir .

COPY api/alembic.ini ./
COPY api/alembic ./alembic
COPY api/app ./app
COPY api/tests ./tests
COPY --from=front /front/dist ./static

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
