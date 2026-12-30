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

## Authentication and cookies

The API uses a session cookie, which browsers send only when the web app and API are **the same site**. `onrender.com` is on the public suffix list, so `parakh-web.onrender.com` and `parakh-api.onrender.com` are *different* sites: sign-in appears to succeed but later requests are unauthenticated, and `SameSite=None` is blocked by some browsers' tracking protection. Before enabling accounts in production, attach a custom domain and serve the web app and API from subdomains of it (for example `app.example.com` and `api.example.com`). `PARAKH_ENV=production` forces `Secure` cookies; do not override it. Create the first administrator with `python scripts/manage_users.py create --role admin` from a Render shell. See [security model](architecture/security.md) for rate-limit and proxy-address caveats.

## Before going live

- Use a paid Render database and web-service plan for a reliable public launch; free instances can sleep and are not suitable for a dependable OCR workflow.
- Add the final custom domain to both Render services, then replace the two URL environment values with those HTTPS domains.
- Keep `PARAKH_DATABASE_URL` managed by Render. Do not paste database passwords into the repository or frontend environment variables.
- The bundled Open Food Facts India data is covered by the attribution in [data licenses](data-licenses.md). OCR output is an extraction candidate and still requires review.
- **Image storage is not durable on a default Render web service.** The local-filesystem driver writes to the instance disk, which is ephemeral; images would vanish on redeploy. Before enabling real uploads in production, attach a persistent disk (a paid feature) or approve an S3-compatible provider so a driver can be added. Set `PARAKH_STORAGE_DIR` to the persistent mount, and set `PARAKH_STORAGE_SIGNING_KEY` (the API refuses to start in production without it).
- Schedule `python scripts/run_maintenance.py` at least hourly (for example a Render cron job). Without it, images are never expired and failed account deletions are never retried. No scheduler has been created and nothing has been deployed.
- Set `PARAKH_BACKUP_RETENTION_DAYS` to the database provider's real backup retention.
