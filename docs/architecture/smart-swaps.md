# Better food choices

`GET /products/barcode/{barcode}/swaps?avoid=milk,nuts` returns substitutes for a product.
Code: `apps/api/parakh_api/swaps.py`. No model writes or ranks anything.

## Steps
1. **Type.** From the record's name and category, checked against its aisle. Unidentified foods,
   cooking ingredients, supplements and infant food get nothing.
2. **Concerns.** Sugars, salt, fat and saturated fat that are medium or high on the UK
   front-of-pack bands, and fibre under 3 g per 100 g in solid food.
3. **Role.** Quick meal, crunchy snack, sweet snack, drink, protein food, and so on (`ROLES`).
4. **Candidates.** Packaged products of the kinds that can take that role, plus `data/foods`.
   A meal, snack or drink is never answered with another of itself. Paneer, cheese, milk, curd,
   bread, nuts and spreads may be. The same brand is never suggested.
5. **Comparison.** Packaged products per 100 g or ml; unpackaged foods serving for serving.
6. **Result.** A concern must improve (or fibre or protein). A large rise in sugars, sodium or
   saturated fat rules a food out.

## Groups
| Response field | Shown as | Rule |
|---|---|---|
| `better` | Better nutritional fit | Improves a concern, no worse sugars, sodium or saturated fat, none of them missing |
| `options` | Alternative options | Helps in some way, with trade-offs or missing values |
| `homemade` | Simple homemade choices | From the food library; may be an idea with no numbers |

## Food library
`scripts/build_food_library.py` builds `data/foods/alternatives.json` from USDA FoodData Central,
SR Legacy. Meals are the sum of stated ingredients, without salt. Roasted chana, roasted makhana
and vegetable poha have no suitable record, so they carry no numbers. Dalia uses USDA bulgur.
Indian Food Composition Tables were not used: their redistribution terms were not confirmed.
Nothing here has been reviewed by a dietitian.

## Safeguards
Missing is never zero, added sugars are never inferred, contradictory records are dropped, and
absent allergens are never described as absent. With `avoid` set, packaged products that declare no
allergens at all are left out. No prices are stored or shown.

## Checking
`python scripts/evaluate_swaps.py --examples` runs every product and fails on a broken rule.

## Limits
Type detection is keyword based. Serving sizes are often assumed. Packaged records are community
data. Vegetarian status of packaged products is not known. Flour gets no suggestions, and bread
has no homemade option.
