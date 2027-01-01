# Nutrition values, reference values and classifications

Code: `apps/api/parakh_api/nutrition.py` (observations, sizes), `reference_values.py` (FSSAI), `intelligence/health.py` (bands and statements), `apps/web/src/lib/nutrition.ts` (quantity calculations).

## Canonical identifiers

`energy` (kcal), `protein`, `carbohydrates`, `sugars` (**total** sugars), `added_sugars`, `fat`, `saturated_fat`, `trans_fat`, `fiber`, `salt` (all g), `sodium` (mg). Values are per 100 g, or per 100 ml for liquids.

## Provenance

Each observation keeps the value and unit as supplied (`original_field`, `original_value`, `original_unit`), the normalised `value` and `unit`, provider, retrieval time, review state, `derivation` (empty when supplied) and `issues`. Open Food Facts supplies sodium in grams; it is stored in milligrams with the original kept.

## Sodium and salt

- Salt (g) = sodium (mg) x 2.5 / 1000; sodium (mg) = salt (g) x 400.
- A value is calculated only when it is absent, and is labelled as calculated. Supplied values are never replaced.
- A supplied pair differing by more than the larger of 0.05 g salt or 5 % is flagged on both and used for neither.
- Sodium is shown and counted; salt appears as its equivalent, in one row and one warning. Both observations are kept.
- Open Food Facts normally returns both, and does not say which one was typed from the pack.

## Total and added sugars

Neither is derived from the other. A provider value marked as an estimate (`added-sugars_modifier`) is kept, flagged and not used. Only added sugars are compared with the 50 g reference.

The bundled added-sugar and trans-fat values come from `scripts/fetch_product_extras.py`, because the search service used for other details does not return them. Products it has not read show both as not available.

## Other checks

Values that cannot exist (over 100 g per 100 g, sodium over 40,000 mg, energy over 900 kcal) and parts larger than their total (added above total sugars, saturated above total fat) are shown as needing a check and not used. Negative and non-numeric values are rejected. Missing is never zero.

## Sizes and quantities

Serving and pack sizes are read only when unambiguous ("78 g", "1 portion (30 g)", "4 x 70 g"). A gram size is not applied to per-100 ml values or the reverse. Every amount is `per-100 value x quantity / 100`, rounded only for display.

## Daily reference values (FSSAI)

[Food Safety and Standards (Labelling and Display) Regulations, 2020, regulation 5(3)(b)](https://fssai.gov.in/docs/food-law/regulations/Comp_Labelling_Display_Version_IX_04_12_2026.pdf), notified 17 November 2020; compendium Version IX dated 04.12.2026. Average adult, 2000 kcal a day: energy 2000 kcal, total fat 67 g, saturated fat 22 g, trans fat 2 g, added sugar 50 g, sodium 2000 mg (5 g salt).

There is no value for total sugars, protein, carbohydrates or fibre, so no percentage is shown for them. WHO advice is cited in health statements but never used as a reference value.

## "High" and "Medium" bands

[UK Department of Health front-of-pack guidance](https://assets.publishing.service.gov.uk/media/5a80cd03ed915d74e33fc7c5/FoP_Nutrition_labelling_UK_guidance.pdf), tables 2 and 3. **These are not Indian law.** A value must be above the limit.

| Per 100 g / ml | Food: medium above | Food: high above | Drink: medium above | Drink: high above |
| --- | --- | --- | --- | --- |
| Total fat (g) | 3 | 17.5 | 1.5 | 8.75 |
| Saturated fat (g) | 1.5 | 5 | 0.75 | 2.5 |
| Total sugars (g) | 5 | 22.5 | 2.5 | 11.25 |
| Salt (g) | 0.3 | 1.5 | 0.3 | 0.75 |

Also "high" when one serving of a food over 100 g holds more than 21 g fat, 6 g saturates, 27 g sugars or 1.8 g salt, or a drink serving over 150 ml holds more than 10.5, 3, 13.5 or 0.9 g.

No band applies to trans fat (a declared amount is shown as a note), to added sugars, or to a liquid that is not recognisably a drink, such as oil. "Drink" is decided from words in the name and category, which is a heuristic.

## Ingredient notes

Hydrogenated fat, synthetic colours, sweeteners and MSG are read from the ingredient list. They carry no quantity and are never rated High or Medium. Hydrogenated fat is reported as partially, fully or unspecified; no trans-fat amount is inferred. FSSAI requires trans fat to be declared where these fats are used.

Total sugars are never described as added or free sugars. WHO's sugar advice concerns free sugars, which labels do not state.

## Additives and pack checks

A class and its sub-type (E322, E322(i)) are shown as the sub-type; letter variants such as E150a and E150d stay separate. `data/reviews/label-checks.json` records differences found between a record and its pack photos. It annotates a barcode and never changes provider values.

## Not covered

Label-photo reading shows the nutrients it recognises but does not read added sugars. Nothing here is checked against physical packs.

## Measurement basis and catalogue sorting

The provider labels values "per 100 g" by default, including for many drinks. `record_basis` (`intelligence/health.py`) therefore reads, in order: an explicit 100 ml basis, the unit of the pack quantity, then a volume written in the name. A record in the drinks aisle with none of these is `unknown`: it shows "per 100 g or ml", gets no High or Medium band and is not ranked. Powders, mixes, tea and coffee stay in grams.

Energy below a quarter of what the record's own protein, carbohydrate and fat provide (when that is over 20 kcal) is flagged `implausible_value`.

Nutrient sorting in `GET /products` ranks usable values on one basis (`basis=g` or `ml`). All other matches follow unranked; a missing value is never treated as zero. "Most popular" means Indian barcodes with photos first, then Open Food Facts scan counts. There is no "recently added" sort because records carry no date of addition.
