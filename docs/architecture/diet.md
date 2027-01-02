# Diet plan and reminders

## What it is
A rules-based planner. No model writes meals or numbers. It draws on 133 home-style Indian dishes
(`scripts/indian_dishes.txt`, built into `data/foods/indian-dishes.json` by `scripts/build_indian_dishes.py`)
and on the fruit and nuts of the food library.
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

## How a week is built
- Lunch and dinner are roti or rice with a dal (or egg, fish, chicken), a sabzi and a salad or raita; some meals
  are one-pot dishes such as khichdi. Breakfast is a regional dish with its usual accompaniment.
- Dishes are filtered by diet, allergies, dislikes, conditions, region and cooking time, then ranked by goal and
  favourites with a per-person random element. Recently eaten dishes, including last week's, rank lower.
- Portions are scaled to the energy target in rotis, katori and pieces, with sensible upper limits.
- Dal, sabzi and the rest are chosen dish by dish; no fixed menus are stored.

The dishes are our own recipes. The Indian Nutrient Databank was considered and not used: no licence for
redistribution was found.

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
No price data, so budget is not used. Dishes cover north, south, west and east
Indian food; the north-east is not yet represented. Recipes give ingredients without cooking steps and have not
been kitchen-tested. Values are estimates. Delivery to a real browser push service has not been verified end to end.
