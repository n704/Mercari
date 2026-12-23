# 001: Mercari data layer

- **Status:** done
- **Owner:** George Tony
- **Date:** 2026-12-23

## Problem
The agent needs reliable, typed Mercari data before any LLM work can start. Listings are rendered client-side and the JSON behind them is undocumented, so access and parsing must sit behind one small interface that the rest of the code can trust and tests can fake.

## Goals / Non-goals
- Goal: search with keyword, price, condition, and sort filters.
- Goal: fetch full details, including seller rating, for one listing.
- Goal: handle both listing kinds that searches return: individual sellers and Mercari Shops.
- Goal: report distinct errors that later phases can explain to the user.
- Non-goal: LLM tools, ranking, trimming results for the model (Phase 2).
- Non-goal: login, purchasing, messaging, pagination past the first 120 results, category or brand filters, image analysis.

## Verified behaviour
Checked on the live site on 2026-12-23.

| Topic | Finding |
|---|---|
| Search page | `/search?keyword=…&status=on_sale`; data comes from the `POST …/v2/entities:search` response |
| Filters | `price_min`, `price_max`, `item_condition_id=1,2,3` are applied |
| Sort | `sort=price&order=asc` and `sort=created_time&order=desc` are applied. The default is relevance. |
| No matches | Normal response with an empty `items` list |
| Individual listing | `itemType` is `ITEM_TYPE_MERCARI`; page `/item/{id}`; data from `GET …/items/get?…`, under `data` |
| Shops listing | `itemType` is `ITEM_TYPE_BEYOND`; page `/shops/product/{id}`; data from `GET …/v1/marketplaces/shops/products/{id}` |
| Seller rating | Individual: `seller.star_rating_score`, `num_ratings`, `ratings.good/normal/bad`. Shops: `productDetail.shop.shopStats.score` and `reviewCount` |
| Missing listing | The page itself returns HTTP 404 |
| Number types | Search and Shops send prices as strings; individual item pages send integers |

Checked during task 2:

| Topic | Finding |
|---|---|
| Sold item | Individual: `status` is `sold_out` or `trading`. Shops: every entry in `variants` has `soldOut: true` |
| Auction | `auction` in search results, `auction_info` on the item page. `price` is the current highest bid. |
| Conditions | IDs 1 to 6, best to worst. Shops item pages give only the label, not the ID. |
| Who pays shipping | Seller-paid is ID `2` for individual listings but `1` on Shops pages, so the text `code` is used there. Shops search results send `0`, treated as unknown. |

## Acceptance criteria
Offline, against fixtures:
- [x] AC1. Given a `SearchQuery` with every filter set, when the URL is built, then it has the parameters above, with Japanese keywords correctly encoded.
- [x] AC2. Given an empty keyword, a negative price, or `price_min > price_max`, then `SearchQuery` raises a validation error.
- [x] AC3. Given a search response with both listing kinds, then each becomes a `ListingSummary` with an integer yen price, condition, and correct page URL.
- [x] AC4. Given an empty search response, then the result is an empty list, not an error.
- [x] AC5. Given one malformed listing among valid ones, then it is skipped with a logged warning. Given a non-empty response where every listing is malformed, then `FormatChangedError` is raised.
- [x] AC6. Given an individual or a Shops detail response, then both become the same `ListingDetail` type with description, condition, shipping, availability, and seller rating.
- [x] AC7. Given a detail response without optional fields such as seller rating, then those fields are `None` and parsing succeeds.
- [x] AC8. Given a listing whose status is anything other than on sale, then `is_available` is false.
- [x] AC9. Timeout, HTTP 404, HTTP 403 or 429, and unexpected JSON raise `MercariTimeoutError`, `ListingNotFoundError`, `BlockedError`, and `FormatChangedError`. Only a timeout is retried, once.
- [x] AC10. Two page loads in a row are at least the configured delay apart, tested with a fake clock.
- [x] AC11. Fixtures contain no real seller names, seller IDs, or shop names.

Live (`pytest -m live`):
- [x] AC12. A search with keyword, price range, and condition returns listings that all satisfy the filters.
- [x] AC13. Opening one individual listing from that search returns a non-empty description and a seller rating.
- [x] AC14. Opening one Shops listing returns a `ListingDetail`.

## Design
Three modules, so that parsing is testable without a browser:

- `models.py`: frozen Pydantic models `SearchQuery`, `ListingSummary`, `ListingDetail`, `SellerRating`; enums `Condition`, `SortOrder`, `ListingKind`
- `parsing.py`: pure functions from Mercari JSON to models. The only place that knows Mercari's field names.
- `scraper.py`: `MercariScraper`, a context manager that owns the browser, plus the error classes

```python
with MercariScraper() as mercari:
    results: list[ListingSummary] = mercari.search(SearchQuery(keyword="...", price_max=20000))
    detail: ListingDetail = mercari.get_listing(results[0].id, results[0].kind)
```

Choices:
- **Synchronous Playwright.** Pages load one at a time by policy, so async would add complexity for no gain.
- **One browser for the session**, opened on first use, with a default delay of 1.5 seconds between page loads.
- **Images, fonts, and media are not loaded**, to save time and bandwidth. If this stops the data from arriving, drop it.
- **Auctions are flagged** with `is_auction`, because the price is a current bid and not a purchase price.
- **Seller names are not stored.** Recommendations need only the rating.

Rejected: reading the rendered page with CSS selectors (fragile, less data); calling the API directly (see ADR 0001); skipping Shops listings (they are a normal part of results and often new goods).

## Tasks
- [x] 1. Extend ADR 0001 and the access rule in `AGENTS.md` to cover `/shops/product/` pages, which `robots.txt` does not disallow. Files: `docs/decisions/0001-mercari-data-access.md`, `AGENTS.md`. Proven by: review.
- [x] 2. Capture trimmed, anonymised fixtures, and check the unverified items above. Files: `scripts/capture_fixtures.py`, `tests/fixtures/*.json`. Proven by: `tests/test_fixtures.py` (AC11).
- [x] 3. Models and validation. Files: `src/mercari_shopper/models.py`. Proven by: `tests/test_models.py` (AC2).
- [x] 4. Parsing for search, individual, and Shops responses. Files: `src/mercari_shopper/parsing.py`. Proven by: `tests/test_parsing.py` (AC3 to AC8).
- [x] 5. URL building, browser handling, delay, retry, and errors. Files: `src/mercari_shopper/scraper.py`. Proven by: `tests/test_scraper.py` (AC1, AC9, AC10).
- [x] 6. Live tests. Files: `tests/test_live_mercari.py`. Proven by: `pytest -m live` (AC12 to AC14), then a full `/verify`.

## Risks & rollout
- **Mercari changes its JSON.** Optional fields tolerate absence, required ones raise `FormatChangedError`, and live tests detect the change.
- **Mercari blocks the browser.** Raise `BlockedError` and stop. No workaround.
- **Live results vary.** Live tests check properties such as "within budget", never specific listings.
- **Terms of service are unreviewed.** Volume stays low and only public pages are read.
- Nothing here is irreversible: the code only reads public pages.

## Notes / deviations
- `scraper.py` was split further than planned so that each module has one job: `browser.py` opens pages, `loading.py` adds the delay and the retry as wrappers, `urls.py` builds addresses, `errors.py` holds the error classes, and `interfaces.py` holds the protocols. Tests follow the same split.
- Added `BrowserUnavailableError`, so a missing Chromium gives an install hint.
- Listing IDs are validated before being placed in an address, because in Phase 2 they come from the model.
- Browser error handling is tested with real Chromium against a local server, so the offline tests need Chromium installed.
