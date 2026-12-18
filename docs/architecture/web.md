# Web foundation

**Status:** Day 5 baseline

The Parakh web app is a React + TypeScript + Vite application with Tailwind configured for future component work. The Day 5 shell is mobile-first and takes visual direction from the approved dashboard reference: warm neutral surfaces, compact navigation, food-led scan call-to-action, insight content, and product cards.

## Available routes

| Route | Current purpose |
| --- | --- |
| `/` | Dashboard shell with search, scan call-to-action, insight, and recent scans |
| `/scan` | Capture/upload feature placeholder for Day 8 |
| `/compare` | Comparison feature placeholder for Day 26 |
| `/saved` | Saved-products placeholder |
| `/history` | Scan-history placeholder |
| `/insights` | Evidence insights placeholder |

## API boundary

`src/api/client.ts` is the typed client boundary. It reads `VITE_API_URL`, defaulting to `http://127.0.0.1:8000`, and currently calls the API liveness endpoint. Product discovery and all other API calls are added behind this client on their scheduled days.

## Local commands

```powershell
npm.cmd run dev --workspace @parakh/web
npm.cmd run build --workspace @parakh/web
```

The dashboard uses CSS illustrations and placeholder scan cards until licensed product/packaging assets are available. It must not present those examples as real extracted or reviewed food facts.
