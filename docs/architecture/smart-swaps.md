# Better food choices

`GET /products/barcode/{barcode}/swaps?avoid=milk,nuts&diet=vegan&occasion=tea&seen=a,b`
returns grouped suggestions. `GET /foods/{id}` returns one food with its ingredients and sources.
Code: `apps/api/parakh_api/swaps.py`. No model writes or ranks anything.

## Steps
1. **Experience.** The product's family gives a slot and traits (`EXPERIENCE`): sweet or savoury,
   crunchy, creamy, cold, meal, drink. Words in its name give its flavour.
2. **Concerns.** Sugars, salt, fat and saturated fat that are medium or high on the UK
   front-of-pack bands, and fibre under 3 g per 100 g in solid food.
3. **Candidates.** Library foods and packaged products whose traits fit the slot (`offers`).
4. **Filters.** Diet, allergens to leave out, occasion and already seen ids (`SwapContext`).
5. **Nutrition.** Foods are compared serving for serving, packaged products per 100 g or ml.
   Something must improve; a large, material rise in sugars, sodium or saturated fat excludes.
6. **Variety.** Score = nutrition + shared experience + a stable per-product tie-break, then each
   pick is discounted when it repeats a food group or main ingredient (`diverse`).

## Food library
`scripts/build_food_library.py <sr_legacy.zip>` builds `data/foods/alternatives.json` from USDA
FoodData Central, SR Legacy. Foods without a suitable record carry no numbers and are shown as
ideas. `scripts/fetch_food_photos.py` fetches openly licensed photos; review them by eye, since
article pictures are often wrong. Foods without a photo show their name.

## For a future diet planner
Pass goals, schedule or allergies through `SwapContext`. Nothing is assumed about anyone's
requirements, and diet planning is not implemented.

## Checking
`python scripts/evaluate_swaps.py --examples` runs every product, fails on a broken rule and
reports how often suggestions repeat.

## Limits
Type detection is keyword based. Serving sizes are often assumed. Packaged records are community
data. Drinks, milk and paneer have few suitable candidates, so their lists repeat. Indian Food
Composition Tables were not used. Nothing has been reviewed by a dietitian.
