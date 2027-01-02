# Production image: the website, the API and the label reader in one service.
FROM node:22-slim AS web
WORKDIR /src
COPY package.json package-lock.json ./
COPY apps/web/package.json apps/web/package.json
RUN npm ci
COPY apps/web apps/web
RUN VITE_API_URL=/api npm run build --workspace @parakh/web

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/apps/api \
    PARAKH_WEB_DIR=/app/web \
    PORT=8000

WORKDIR /app

RUN apt-get update \
    && apt-get install --no-install-recommends -y git libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml /app/pyproject.toml
RUN pip install --no-cache-dir . \
    && git clone https://github.com/karemdm/nutrilabel-ocr.git /tmp/nutrilabel \
    && git -C /tmp/nutrilabel checkout 4c978ac6805b106cd4b845964b1ca002e90a766b \
    && pip install --no-cache-dir "/tmp/nutrilabel[rapidocr]" \
    && rm -rf /tmp/nutrilabel

COPY alembic.ini /app/alembic.ini
COPY apps/api /app/apps/api
COPY scripts /app/scripts
COPY data/seeds /app/data/seeds
COPY data/reviews /app/data/reviews
COPY data/foods /app/data/foods
COPY --from=web /src/apps/web/dist /app/web

EXPOSE 8000

# The database is updated before the server starts (one instance, so one release does it;
# free hosts have no separate pre-deploy step). Render's proxy is the only
# way in, so its forwarded client address is used for sign-in rate limits.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn parakh_api.site:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
