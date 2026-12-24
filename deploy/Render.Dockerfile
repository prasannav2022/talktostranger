FROM node:22-bookworm-slim AS client
WORKDIR /client
ENV NEXT_TELEMETRY_DISABLED=1 VT_STATIC_EXPORT=1 RAYON_NUM_THREADS=2
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build && test -f out/index.html

FROM python:3.12-slim-bookworm AS encoder
COPY deploy/render_model.py /tmp/render_model.py
RUN pip install --no-cache-dir sentencepiece==0.2.1 protobuf==5.29.6 && python /tmp/render_model.py

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 COMPACT_MODEL_PATH=/opt/encoder \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MALLOC_ARENA_MAX=2 TOKENIZERS_PARALLELISM=false
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY deploy/requirements-render.txt ./
RUN pip install --no-cache-dir -r requirements-render.txt
COPY --from=encoder /opt/encoder /opt/encoder
COPY apps/ai-service/schema.sql ./
COPY apps/ai-service/match ./match
COPY --from=client /client/out ./site
USER 10001
CMD ["sh","-c","exec uvicorn match.render_host:factory --factory --host 0.0.0.0 --port ${PORT:-10000} --no-proxy-headers --no-access-log"]
