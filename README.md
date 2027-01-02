# Parakh (परख)

**Know your food.** Parakh is a web application that helps people read the labels of packaged food sold in India, choose better, and plan their meals with reminders.

It shows what a label says, where each value came from, and what is missing. It does not invent health scores, and it keeps unverified catalogue data and machine-read text separate from anything checked against a pack.

> **Status:** version 0.1.0. The application runs locally and is covered by automated tests. It is not yet deployed as a public service.

## Contents

- [Features](#features)
- [Technology](#technology)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [API](#api)
- [Testing](#testing)
- [Project structure](#project-structure)
- [Data sources and licences](#data-sources-and-licences)
- [Trust, privacy and health](#trust-privacy-and-health)
- [Deployment](#deployment)
- [Known limitations](#known-limitations)
- [Documentation](#documentation)

## Features

### Find a product

- Search by product name, brand, category, barcode or ingredient, with live Open Food Facts results when local matches are few.
- Browse by aisle, with filtering, sorting and paging.
- Scan a barcode with the camera, or type it in.
- Upload a photo of a label to read its nutrition and ingredient text, then review and correct the result.

The bundled catalogue holds 5,458 products sold in India across 13 aisles, 5,200 of them with photographs.

### Understand it

- Nutrition per 100 g, per serving and per pack where the data allows.
- Sodium and salt shown as different things; total sugars and added sugars kept apart.
- A "What to watch" section explaining health concerns linked to high amounts, with sources.
- Ingredients, allergens and additives, with additive codes shown by name.
- The source and review status of every record. Missing, unavailable and zero are never treated as the same.

### Choose better

- Up to four better alternatives for a product, often from a different kind of food, each with the reasons and the trade-offs.
- A library of 101 foods with photographs and nutrition figures.
- Side-by-side comparison of two products.
- Saved products and history.

### Plan and stick to it

- A daily meal plan built from published guidance, using your age, weight, height, activity, food preference, allergies and goal.
- Plans that account for diabetes, high blood pressure, heart disease, fatty liver, pregnancy and breastfeeding.
- Swap a meal, add your own, and track progress. A meal can be marked done only once its time has arrived.
- Reminders for meals, preparation and water, daily and weekly summaries, quiet hours, pause and snooze, with browser push notifications.

Plans are not produced for people under 18, or for kidney disease, cirrhosis, eating disorders, gut conditions or other unlisted conditions.

### Stay informed

- Daily food and health headlines from WHO, The Indian Express, The Hindu and Mint (headline and link only).
- Source-linked guides to reading labels.

### Accounts

Browsing needs no account. Label upload, review and diet plans do. Passwords are hashed with Argon2, sessions are server-side with CSRF protection, users see only their own data, and an account can be deleted from the app.

## Technology

| Area | Implementation |
| --- | --- |
| Web | React 18, TypeScript, Vite, React Router |
| API | Python, FastAPI, Uvicorn |
| Data | PostgreSQL, SQLAlchemy 2, Alembic |
| Label reading | NutriLabel OCR with RapidOCR, in an isolated worker process |
| Notifications | Web Push (VAPID) with an in-process reminder scheduler |
| Tests | pytest, Node test runner, TypeScript checks, GitHub Actions |

## Getting started

### Requirements

- Node.js 22 or newer
- Python 3.12 or newer
- PostgreSQL

### Setup (PowerShell)

Create a PostgreSQL database and user, then:

```powershell
npm ci
python -m pip install ".[dev]"
Copy-Item .env.example .env
```

Set `PARAKH_DATABASE_URL` in `.env` to your database. The URL must start with `postgresql+psycopg://`.

The API reads settings from the environment rather than from `.env`, so load the file, apply the migrations and start the server:

```powershell
Get-Content .env | Where-Object { $_ -match '^\s*[^#].*=' } | ForEach-Object { $k, $v = $_ -split '=', 2; Set-Item "env:$($k.Trim())" $v.Trim() }
python -m alembic upgrade head
python -m uvicorn parakh_api.main:app --app-dir apps/api --reload
```

In a second terminal:

```powershell
npm.cmd run dev --workspace @parakh/web
```

Open <http://localhost:5173>. Use `localhost`, not `127.0.0.1`, or the sign-in cookie is not sent. The API health check is at <http://127.0.0.1:8000/health>.

### Create an administrator

```powershell
python scripts/manage_users.py create --email you@example.com --role admin
```

Roles are `user`, `reviewer` and `admin`.

### Label reading (optional)

To read label photos locally, set `PARAKH_OCR_PYTHON` to a Python environment that has NutriLabel OCR with its `rapidocr` extra. The Docker image installs it automatically. Search and barcode lookup work without it.

## Configuration

Common settings are listed below; [.env.example](.env.example) has more. Never commit real secrets.

| Variable | Purpose |
| --- | --- |
| `PARAKH_ENV` | `development` or `production` |
| `PARAKH_DATABASE_URL` | PostgreSQL connection |
| `PARAKH_WEB_ORIGINS` | Web origins allowed to call the API |
| `PARAKH_STORAGE_DIR` | Private directory for uploaded images |
| `PARAKH_STORAGE_SIGNING_KEY` | Signs short-lived image links; required in production, at least 32 characters |
| `PARAKH_VAPID_PUBLIC_KEY`, `PARAKH_VAPID_PRIVATE_KEY`, `PARAKH_VAPID_SUBJECT` | Push notification keys. In development they are generated in `.local/` |
| `PARAKH_DIET_SCHEDULER` | Set to `0` to turn off the reminder scheduler |
| `PARAKH_OCR_PYTHON` | Python environment for label reading |

### Maintenance

Run `python scripts/run_maintenance.py` on a schedule to apply image retention (90 days by default, provisional) and retry deletions.

## API

Interactive documentation is served by FastAPI at <http://127.0.0.1:8000/docs> while the API is running.

| Area | Main routes |
| --- | --- |
| Catalogue | `GET /products`, `/products/search`, `/products/aisles`, `/products/barcode/{barcode}` |
| Alternatives | `GET /products/barcode/{barcode}/swaps`, `/foods/{food_id}` |
| News | `GET /insights/news` |
| Accounts | `/auth/register`, `/auth/login`, `/auth/logout`, `/auth/me`, `DELETE /me` |
| Label reading | `/extractions/nutrition`, `/extractions/ingredients`, `/extraction-runs`, `/scans` |
| Saved items | `/me/products` |
| Diet and reminders | `/diet/profile`, `/diet/plan`, `/diet/meals`, `/diet/progress`, `/diet/reminders`, `/diet/reminder-settings`, `/diet/push` |

More detail is in [API architecture](docs/architecture/api.md).

## Testing

```powershell
python -m pytest -q
npm.cmd run check
npm.cmd run test --workspace @parakh/web
npm.cmd run build --workspace @parakh/web
```

Run the backend tests in a terminal where `.env` has not been loaded. GitHub Actions runs the same checks on every push to `main` and on pull requests.

## Project structure

```text
apps/
  api/            FastAPI application, migrations and Docker image
  web/            React application
data/
  seeds/          India catalogue snapshot
  foods/          Food library and photo credits
docs/             Architecture, licences, deployment and research notes
packages/domain/  Shared domain models
scripts/          Catalogue, food library, user and maintenance tools
tests/            Backend tests
render.yaml       Render Blueprint
```

## Data sources and licences

| Data | Source | Licence |
| --- | --- | --- |
| Product catalogue and additive names | [Open Food Facts](https://world.openfoodfacts.org/) | ODbL 1.0 |
| Product photographs | Open Food Facts contributors | CC BY-SA 3.0 |
| Food nutrition | USDA FoodData Central, SR Legacy | Public domain |
| Food photographs | Wikimedia Commons | Per photo; see [photo-credits.json](data/foods/photo-credits.json) |

Packaging artwork and brand names remain the property of their owners. See [data licences](docs/data-licenses.md) and [third-party notices](docs/third-party-notices.md).

## Trust, privacy and health

- Catalogue records are discovery data, not facts verified by Parakh. Check the pack.
- Text read from a photo is a candidate until someone confirms it.
- Diet plans and food suggestions use published guidance (ICMR-NIN, WHO and others, linked in the app). **No doctor or dietitian has reviewed them.** Nutrition values are estimates.
- Parakh is not a medical device and makes no allergen-safety, legal or regulatory-compliance decisions.
- Do not rely on reminders for medicine or urgent care.
- Uploaded label photos are stored privately and can be deleted by their owner. See [storage and retention](docs/architecture/storage-and-retention.md).

## Deployment

The repository includes a Dockerfile and a Render Blueprint, with notes in [Render deployment](docs/deployment-render.md). **They have not yet been used for a live deployment and need changes first:**

- A managed database URL beginning `postgresql://` must be converted to `postgresql+psycopg://`.
- `PARAKH_STORAGE_SIGNING_KEY` must be set.
- The web app and the API must share a site (a custom domain) for sign-in to work.

## Known limitations

- Catalogue data is community-contributed and can be incomplete or out of date.
- There is no price data, so alternatives are not compared by cost.
- Label reading needs human review.
- Push notification delivery has not yet been verified on real devices.
- Privacy policy, terms and retention periods are drafts awaiting legal review.

## Documentation

- [System overview](docs/architecture/system-overview.md)
- [Domain model](docs/architecture/domain-model.md) and [database](docs/architecture/database.md)
- [Nutrition rules](docs/architecture/nutrition.md)
- [Better alternatives](docs/architecture/smart-swaps.md)
- [Diet plans and reminders](docs/architecture/diet.md)
- [Security model](docs/architecture/security.md)
- [Web application](docs/architecture/web.md)
- [Product scope](docs/product/scope.md)
- [Contributing](CONTRIBUTING.md)
