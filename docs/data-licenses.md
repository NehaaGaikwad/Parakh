# Third-party data attribution

## Open Food Facts India catalogue snapshot

`data/seeds/openfoodfacts-india.json` is an India-focused Open Food Facts snapshot used only for product discovery. It contains catalogue data supplied by Open Food Facts contributors and is licensed under the Open Database License (ODbL) v1.0.

- Source: [Open Food Facts](https://world.openfoodfacts.org/)
- Attribution: “Data © Open Food Facts contributors, ODbL licensed.”
- Imported source snapshot: `armaanux/openlabel` `OFF_INDIA_VERSION 2`
- Retrieval date recorded in the seed metadata: 2026-12-18

This catalogue is not a Parakh-reviewed label dataset. Every result remains `not_evaluated`, retains its provider source, and should be refreshed from the upstream provider before making product claims. Any redistribution or derivative database must comply with the ODbL terms.

## Product details and photographs

`data/seeds/openfoodfacts-india-details.json.gz` holds names, label details and image links fetched from the Open Food Facts search service by `scripts/fetch_catalogue_details.py`. The data is ODbL v1.0. Product photographs are hotlinked from `images.openfoodfacts.org` and are licensed CC BY-SA 3.0 by their contributors; keep the on-site attribution wherever they are shown. Packaging artwork and brand marks in those photographs remain the property of their owners.

`data/seeds/openfoodfacts-india-product-extras.json.gz` holds added-sugar and trans-fat values read from individual Open Food Facts product records by `scripts/fetch_product_extras.py` (ODbL v1.0).
