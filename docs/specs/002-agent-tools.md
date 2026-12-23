# 002: Agent tools

- **Status:** done
- **Owner:** George Tony
- **Date:** 2026-12-23

## Problem
The model can only reach Mercari through tools. It needs a few clear ones, results short enough to reason over, and errors it can recover from. The user needs a guarantee that every recommended listing is real, on sale, and correctly priced, which a prompt alone cannot give.

## Goals / Non-goals
- Goal: three tools: search, open a listing, present recommendations.
- Goal: enforce facts and hard limits in code, and leave judgement about fit to the model.
- Goal: test everything with a fake `ListingSource`, without a browser or an API key.
- Non-goal: calling the Claude API, the system prompt, turn limits (Phase 3).
- Non-goal: formatting output for the terminal (Phase 4).
- Non-goal: category or brand filters, comparing prices with past sales.

## The tools

| Tool | Input | Returns to the model |
|---|---|---|
| `search_mercari` | `keyword`; optional `price_min`, `price_max`, `conditions`, `sort` | Up to 20 listings: ID, name, price, condition, brand, shipping. Also how many matched on the first page and how many were left out. |
| `get_item_details` | `item_id` | Description (first 1,000 characters), price, condition, availability, shipping, likes, seller rating |
| `present_recommendations` | `budget_max_yen` (a number, or null if the user gave none); 1 to 3 `picks`, best first, each with `item_id`, `reasons`, `drawbacks`; `shortfall_reason` | Confirmation, or every problem found |

Conditions are named `new`, `like_new`, `good`, `fair`, `worn`, and `poor` instead of Mercari's numbers, because names are harder for a model to mix up.

## Acceptance criteria
Offline, with a fake `ListingSource`:

**Definitions**
- [x] AC1. Each tool definition has a name, a description saying when to use it, `strict: true`, and a schema with `additionalProperties: false`. Building the definitions twice gives identical output, so prompt caching works.

**Search**
- [x] AC2. Given valid input, then the source receives the matching `SearchQuery`, and the result lists at most 20 listings in Mercari's order.
- [x] AC3. Given results that include auctions or prices outside the requested range, then those are left out and counted in the result.
- [x] AC4. Given no matches, then the result is a success that says so and suggests broadening the search.

**Details**
- [x] AC5. Given an ID from an earlier search, then the listing is opened with the right kind, and a description over 1,000 characters is cut and marked as cut.
- [x] AC6. Given an ID that no search returned, then the result is an error and no page is opened.
- [x] AC7. Given an item already opened for this request, then the saved details are returned without loading the page again.
- [x] AC8. Given 8 items already opened for this request, then opening another returns an error telling the model to choose from those it has.

**Recommendations**
- [x] AC9. Given picks that were all opened, on sale, and within budget, then the outcome holds the full `ListingDetail` for each pick. Name, price, and link come from it, not from the model.
- [x] AC10. Given a pick that was never opened, is sold, is an auction, is over budget, or is a duplicate, then the result is an error naming each problem, all at once.
- [x] AC11. Given fewer than 3 picks without a `shortfall_reason`, then the result is an error.

**Failures**
- [x] AC12. Given invalid input or an unknown tool name, then the result is an error saying what to fix, and nothing is raised.
- [x] AC13. Given a timeout, or a missing or unreadable listing, then the result is an error suggesting a next step.
- [x] AC14. Given `BlockedError`, `BrowserUnavailableError`, or an unreadable search response, then the exception reaches the caller, because no model action can fix it.

Live (`pytest -m live`):
- [x] AC15. A scripted search, open, and present sequence on the real site produces one valid recommendation.

## Design
A `tools/` package instead of the single `tools.py` in the plan, so each tool has its own file:

- `base.py`: the `Tool` protocol and `ToolResult`
- `session.py`: `ShoppingSession`, which remembers what was found and opened
- `search.py`, `details.py`, `recommend.py`: one tool each
- `toolbox.py`: `Toolbox`, which builds the definitions, validates input, runs the tool, and turns recoverable errors into results

```python
toolbox = Toolbox.for_source(mercari)  # any ListingSource
toolbox.definitions()  # passed to the Claude API
result = toolbox.run("search_mercari", {"keyword": "..."})
result.content, result.is_error  # sent back to the model
result.recommendations  # set only when the request is finished
```

This is the Command pattern: the agent loop knows only `Toolbox`, and adding a tool means adding a class without changing the loop or the other tools.

Choices:
- **Input schemas come from Pydantic models**, through the SDK's `transform_schema`. The schema and the validation then cannot drift apart. It moves limits such as "at most 3" into description text, so Pydantic still checks every input.
- **The model passes only an item ID.** The session already knows the listing kind, and an ID it has never seen is refused.
- **The model states the budget when it recommends.** Only the model reads the user's request, so code cannot tell if it misread the budget. Phase 4 will display the budget used, so that the user can.
- **Auctions are left out.** Their price is a current bid, so budget and price would be misleading. The count tells the user they exist.
- **Shipping not included is shown, not rejected.** Mercari does not give the cost, so the total cannot be checked.
- **Eight opened items per request**, at about 3 seconds each. Follow-ups such as "cheaper ones" start a new allowance but keep what was already found.
- **Results are JSON.** Seller-written text stays inside named fields, and the tool descriptions say it is data, not instructions.

Rejected: returning all 120 results (long, costly, and mostly noise); one tool that searches and opens items together (the model could not shortlist); letting the model write prices and links (they could be wrong).

## Tasks
- [x] 1. `Tool`, `ToolResult`, and `ShoppingSession`. Files: `src/mercari_shopper/tools/base.py`, `session.py`. Proven by: `tests/tools/test_session.py` (AC7, AC8 rules).
- [x] 2. Search tool, and a `FakeListingSource` for tests. Files: `tools/search.py`, `tests/conftest.py`. Proven by: `tests/tools/test_search.py` (AC2 to AC4).
- [x] 3. Details tool. Files: `tools/details.py`. Proven by: `tests/tools/test_details.py` (AC5 to AC8).
- [x] 4. Recommendation tool. Files: `tools/recommend.py`. Proven by: `tests/tools/test_recommend.py` (AC9 to AC11).
- [x] 5. Toolbox: definitions, validation, and error handling. Files: `tools/toolbox.py`. Proven by: `tests/tools/test_toolbox.py` (AC1, AC12 to AC14).
- [x] 6. Live test and layout docs. Files: `tests/test_live_mercari.py`, `AGENTS.md`, `docs/PLAN.md`. Proven by: `pytest -m live` (AC15), then a full `/verify`.

## Risks & rollout
- **The API might reject a schema.** Phase 2 has no API calls, so this is first checked by Phase 3's live run. Schemas stay simple to reduce the risk.
- **The model may misuse a tool.** Descriptions are a first version, to be tuned from real runs in Phase 5.
- **An item can sell after it is opened.** The gap is about a minute, so it is not opened again before being recommended.
- **The limits of 20, 8, and 1,000 are estimates.** They are named constants, to be revisited in Phase 5.
- Nothing here is irreversible: the tools only read public pages.

## Notes / deviations
- Added `views.py`, which holds how listings look to the model, shared by the search and details tools.
- Failed page loads also count toward the limit of 8, because the user waits for those too.
- A follow-up request keeps search results but forgets opened details, so an item is checked again before it is recommended later.
- The session remembers only listings shown to the model, so an ID that was left out is refused like an invented one.
