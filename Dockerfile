FROM node:22-bookworm-slim AS web
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci
COPY src ./src
COPY backend/ingredient_rules.json ./backend/ingredient_rules.json
COPY index.html tsconfig.json vite.config.ts ./
ARG BUILD_COMMIT=未知
ENV BUILD_COMMIT=$BUILD_COMMIT
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/data/family.sqlite \
    ENABLE_DEMO=1 \
    TZ=Asia/Shanghai
WORKDIR /app
COPY deploy/requirements.txt /app/deploy/requirements.txt
RUN pip install --no-cache-dir -r /app/deploy/requirements.txt \
    && useradd --uid 10001 --create-home appuser \
    && mkdir /data && chown appuser:appuser /data
COPY --chown=appuser:appuser backend/ /app/backend/
COPY --from=web --chown=appuser:appuser /build/dist/build/h5/ /app/dist/build/h5/
COPY --from=web --chown=appuser:appuser /build/backend/build-info.json /app/backend/build-info.json
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
