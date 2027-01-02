# Diet plan and reminders

## What it is
A rules-based planner over the food library (`data/foods/alternatives.json`). No model writes meals or numbers.
**No plan has been reviewed by a doctor or dietitian**; zero reviewed templates ship with the app.

| Module | Job |
|---|---|
| `diet/evidence.py` | Published figures and their sources |
| `diet/safety.py` | Plans for diabetes, high BP, heart/cholesterol, fatty liver, pregnancy, breastfeeding; refuses under-18s, kidney disease, cirrhosis, eating disorders, other conditions, weight loss when underweight |
| `diet/requirements.py` | Energy, protein, limits and food-group targets |
| `diet/planner.py` | Meal selection, portions, swaps |
| `diet/reminders.py` | Scheduling, quiet hours, snooze, delivery |
| `diet/push.py` | Web Push |
| `diet/api.py` | `/diet` endpoints, all owner-scoped |

Tables are added by migration `20270102_0008`. Deleting the account, or "Delete my diet data", removes them.

## Evidence
- ICMR-NIN 2020: energy per kg by activity, protein 0.83 g per kg.
- ICMR-NIN "My Plate": food-group amounts, restated from secondary summaries; check against the original.
- WHO healthy diet: sodium, free sugars, fats, fibre, fruit and vegetables.
- ICMR-NIN Dietary Guidelines 2024 are copyright: cited for reading, not reproduced.
- Food values: USDA SR Legacy, not the Indian Food Composition Tables.

## Adding a reviewed template
`POST /diet/templates` (admin). Status `verified` needs a registration number and review date. Record only a
real review by a named professional, with permission to reproduce their plan. Verified templates are listed by
`GET /diet/templates`; the planner does not yet build from them.

## Notifications
The API process checks for due reminders every minute. Each reminder has a unique key per user and is claimed
atomically, so it is sent once. Reminders more than two hours late are marked missed.

- Production needs `PARAKH_VAPID_PUBLIC_KEY`, `PARAKH_VAPID_PRIVATE_KEY` and `PARAKH_VAPID_SUBJECT`; push needs HTTPS.
- If the host sleeps when idle, run `scripts/run_diet_reminders.py` from cron, or reminders will be late.
- `PARAKH_DIET_SCHEDULER=0` turns the in-process loop off.

## Limits
No price data, so budget is not used. Cuisine preference covers north and south Indian only. Values are
estimates. Delivery to a real browser push service has not been verified end to end.
