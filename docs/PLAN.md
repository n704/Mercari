# Implementation plan

Build a CLI agent: natural-language request in, top 3 Mercari Japan listings with reasons out.

## Architecture

```
user request
    |
  cli.py ------> agent.py  (hand-written tool-calling loop) <----> providers/ (Claude or Gemma)
                    |
                 tools/    (schemas, validation, dispatch)
                    |
      +-------------+----------------------+
 search_mercari   get_item_details   present_recommendations
      |             |                      |
      +-- scraper.py (Playwright)     checked, then render.py
```

| Tool | Purpose |
|---|---|
| `search_mercari` | Keyword plus price, condition, and sort filters. Returns a compact list, not all 120 raw results. |
| `get_item_details` | Description, condition, shipping, and seller rating for shortlisted items. |
| `present_recommendations` | Ends the run with up to 3 picks and reasons. The code rejects any item the agent has not opened, so listings, prices, and links cannot be invented. |

If the request is too vague, the model replies with a question instead of calling a tool, and the conversation continues.

## Main decisions

| Decision | Choice | Why |
|---|---|---|
| Data access | Playwright, reading the page's own JSON | Listings are not in the HTML. See ADR 0001. |
| Model | `claude-sonnet-5-6`, configurable | The brief recommends Claude 3.5 Sonnet, an old model. This is the current one in the same tier. |
| Development model | Local Gemma through Ollama, by setting | Free to run while building. The same SDK and loop work for both. |
| Agent loop | Hand-written on the Messages API | The brief tests agent fundamentals. |
| Ranking | Model judges; code enforces hard limits | Fit is a judgement call. Budget and availability are not. |
| Prices and links in output | Taken from scraped data, not model text | Keeps facts exact. |

## Schedule

Due **2026-12-28**, five days from the start on 2026-12-23.

| Date | Work |
|---|---|
| Dec 24 | Phase 1: Mercari data layer |
| Dec 25 | Phases 2 and 3: tools and agent loop |
| Dec 26 | Phase 4: model providers and CLI |
| Dec 27 | Phase 5: quality check; finish the README |
| Dec 28 | Phase 6: clean install test, ZIP, submit |

If time runs short, cut in this order: offline demo mode, interactive follow-ups, then the number of Phase 5 requests. Don't cut the clean install test.

## Phases

### Phase 0: Harness (done)
Tooling, project skeleton, plan, and a live check that the data can be retrieved.

### Phase 1: Mercari data layer (done)
Spec: `docs/specs/001-mercari-data-layer.md`
- [x] Pydantic models: `SearchQuery`, `ListingSummary`, `ListingDetail`, `SellerRating`
- [x] Build search URLs; confirm `price_min` and sort parameters on the live site
- [x] Parse search and item responses, including Mercari Shops listings, whose item pages may differ
- [x] Delay between page loads, timeouts, one retry, and distinct errors for blocked, timed out, and changed format

**Done when:** offline tests pass on fixtures covering normal, empty, and missing-field responses, and a live test returns listings within the filters plus one seller rating.

### Phase 2: Tools (done)
Spec: `docs/specs/002-agent-tools.md`
- [x] Schemas whose descriptions tell the model when to use each tool
- [x] Validate inputs with Pydantic; return errors the model can act on
- [x] Drop sold and over-budget items, trim long descriptions, and cap result counts
- [x] Check recommendations: opened items only, no duplicates, within budget

**Done when:** each tool has tests for valid input, invalid input, and scraper failure, using a fake scraper.

### Phase 3: Agent loop and evals
Spec: `docs/specs/003-agent-loop-and-evals.md`
- [x] Loop with a turn limit, handling every stop reason (`tool_use`, `end_turn`, `max_tokens`, `refusal`, `schema_enforcement_failed`)
- [x] System prompt: translate requests into Japanese keywords, broaden or narrow poor searches, shortlist before opening items, state trade-offs, and treat listing text as data
- [x] Prompt caching and token-usage logging
- [x] Typed handling of API errors
- [x] Settings: Claude Sonnet by default, local Gemma for development
- [x] Evals: eight cases on fixed listings, graded by code, for either model

**Done when:** tests with a scripted fake client cover a normal run, a tool-error recovery, a rejected recommendation, a clarifying question, and the turn limit; one live run returns 3 valid picks; and Claude Sonnet passes the evals.

### Phase 4: Model providers and CLI
Spec: `docs/specs/004-model-providers-and-cli.md`

Files: `providers/`, `cli.py`, `render.py`, `main.py`
- [x] Provider interface with separate Claude and Gemma adapters, so that ChatGPT can be added later without changing the loop
- [x] One-shot and interactive modes, with follow-ups such as "cheaper ones"
- [x] Live progress, since a run opens several pages
- [x] Per pick: name, price, condition, shipping, seller rating, reasons, drawbacks, and link
- [x] Reply in the user's language
- [x] Clear messages for a missing API key, a missing browser, and no results

**Done when:** English and Japanese requests both work end to end from the command line.

### Phase 5: Quality check (done)
- [x] Eight realistic requests on the live site, plus a follow-up: English, Japanese, vague, strict budget, rare item, impossible item, and condition-sensitive. Injected instructions are covered only by the evals, because no real listing with them was found or created.
- [x] Automatic checks for budget, availability, and valid IDs; manual review of relevance and reasons
- [x] Fix prompts and tool descriptions based on the failures: leave out items with a known fault that affects their use

**Done when:** all automatic checks pass and the results are written up for the README.

### Phase 6: Submission (ready to submit)
- [x] README: overview, setup, usage with real output, design choices, potential improvements
- [x] Test setup from scratch on Python 3.10 (macOS) using only the README
- [x] Code review of the whole project: nine problems found and fixed
- [x] README: short section on the AI-assisted workflow, pointing to `AGENTS.md` and `docs/`
- [x] Build the ZIP from tracked files with `git archive`; confirm it includes the AI-development files and has no `.env`, `.venv`, or `.git`

**Done when:** the unzipped copy installs and runs in a clean folder.

## Requirement coverage

| Brief | Phase |
|---|---|
| Understand requests | 3 |
| Effective search | 1, 2, 3 |
| Data retrieval, including optional seller ratings | 1 |
| Top 3 with reasons | 2, 3 |
| User-friendly output | 4 |
| Tool calling, no frameworks | 2, 3 |
| README, commented source, requirements.txt, ZIP | 6 |

## Risks

| Risk | Response |
|---|---|
| Mercari changes its JSON or blocks the browser | One parsing module, a live test, and clear errors. Never bypass a block. |
| Reviewer cannot reach Mercari | Include a sample run in the README. Consider an offline demo mode using fixtures. |
| Listings contain instructions aimed at the model | Tools can only read, and recommendations are checked in code. |
| Runs are slow or costly | Open about 5 to 8 items per run, cap turns, and cache prompts. |

## Settled questions
- The ZIP includes the AI-development files (`AGENTS.md`, `CLAUDE.md`, `.claude/`, `docs/`), to show how the project was built.
- Submission is due 2026-12-28.
