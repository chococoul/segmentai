# Image de production de l'API SegmentAI.
#
# Le contexte de build est la RACINE du dépôt (voir render.yaml) : les chemins
# sont donc préfixés par `backend/`.
#
#   docker build -f backend/Dockerfile -t segmentai-api .
#   docker run --rm -p 8000:8000 -e DATABASE_URL=... segmentai-api

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

WORKDIR /app

# libpq est requis par psycopg2 ; curl sert au healthcheck de l'hébergeur.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .

RUN chmod +x entrypoint.sh \
    && useradd --create-home --uid 1001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT}/health" || exit 1

CMD ["./entrypoint.sh"]
