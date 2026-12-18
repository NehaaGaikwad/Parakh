# Deploying Parakh on Render

Parakh deploys as two services plus a managed PostgreSQL database:

- **parakh-web**: React/Vite static site.
- **parakh-api**: FastAPI service in Docker, including the pinned NutriLabel/RapidOCR runtime.
- **parakh-db**: PostgreSQL. Render provides `PARAKH_DATABASE_URL` to the API.

The service definition lives in [`render.yaml`](../render.yaml). The web service is intentionally separate from the API so it can be cached and served efficiently. The API image uses Python 3.12 and installs the OCR dependency at commit `4c978ac`, preventing an unexpected OCR-library update during a later deployment.

## First deployment

1. Push this repository to GitHub, then in Render select **New + → Blueprint** and choose the repository.
2. Render reads `render.yaml` and creates the database, API, and static-site service.
3. Open **parakh-api → Environment** and set `PARAKH_WEB_ORIGINS` to the final web URL (for example `https://parakh-web.onrender.com`). Redeploy the API.
4. Open **parakh-web → Environment** and set `VITE_API_URL` to the final API URL (for example `https://parakh-api.onrender.com`). Redeploy the static site. This is a build-time Vite setting, so a redeploy is required after changing it.
5. Verify `/health`, `/health/ready`, product search, a barcode lookup, and nutrition-image upload from the published site.

Render's static-site rewrite sends direct visits to product URLs back to the React application. CORS permits only local development and the explicit `PARAKH_WEB_ORIGINS` value; no wildcard production origin is used.

## Before going live

- Use a paid Render database and web-service plan for a reliable public launch; free instances can sleep and are not suitable for a dependable OCR workflow.
- Add the final custom domain to both Render services, then replace the two URL environment values with those HTTPS domains.
- Keep `PARAKH_DATABASE_URL` managed by Render. Do not paste database passwords into the repository or frontend environment variables.
- The bundled Open Food Facts India data is covered by the attribution in [data licenses](data-licenses.md). OCR output is an extraction candidate and still requires review.
