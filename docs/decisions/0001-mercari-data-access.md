# 0001: Read Mercari data through a headless browser

- **Status:** accepted
- **Date:** 2026-12-23

## Context
Checked against the live site on 2026-12-23:

| Option | Finding |
|---|---|
| `requests` + BeautifulSoup | The search page returns 200, but its HTML contains no listings. They are rendered client-side. |
| Calling the search API directly | A bare request to `api.mercari.jp/v2/entities:search` returned 400. It would mean imitating Mercari's own client against an undocumented API. |
| Headless Chromium via Playwright | Works. The page's own search response has 120 listings; the first load took about 5 s, an item page about 3 s. |

`robots.txt` on `jp.mercari.com` does not disallow `/search`, `/item/`, or `/shops/product/`. It does disallow `/v2/` on that host. Mercari's terms of service have not been reviewed.

## Decision
Use Playwright to open three kinds of public page, and read the JSON each one requests, with `page.expect_response`:

| Page | Address | Response |
|---|---|---|
| Search | `/search` | `entities:search` |
| Individual seller's listing | `/item/{id}` | `items/get` |
| Mercari Shops (business) listing | `/shops/product/{id}` | `marketplaces/shops/products/{id}` |

Filters and sorting go in the search page's address: `keyword`, `status=on_sale`, `price_min`, `price_max`, `item_condition_id`, `sort`, `order`. Live searches confirmed that they are applied.

- Search results give ID, name, price, condition ID, brand, and shipping payer.
- Listing pages add description, condition label, shipping time, likes, and seller rating counts and stars. Seller ratings are **only** available here.

## Consequences
- Structured data, with no CSS selectors to maintain.
- Reviewers must run `playwright install --only-shell chromium` (about 100 MB).
- Slower than plain HTTP, so the agent fetches details for a shortlist only.
- The JSON shape is undocumented and can change. Parsing stays in one module, tolerates missing fields, and has a live test to catch drift.
