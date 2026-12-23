# Mercari Japan AI Shopper

## Overview

Describe what you want in plain English or Japanese, and this agent searches [Mercari Japan](https://jp.mercari.com), reads the most promising listings, and recommends the best three with reasons and drawbacks.

1. **Understands the request:** item, budget, condition, and intended use.
2. **Searches Mercari** with Japanese keywords and filters, and tries again if the results are poor.
3. **Opens a shortlist** to read each description, condition, shipping time, and seller rating.
4. **Recommends up to three items.** Code checks every pick before you see it.

The model decides what to do through tool calling, in a loop written by hand on the official Anthropic SDK. No agent framework is used.

> **Status:** the data layer, tools, agent loop, and evals are finished. The command-line app is still to come, so for now the agent is started from Python, as shown under [Usage](#usage). So far the full agent has run only on a local development model, not yet on Claude.

## Setup

You need Python 3.10 or later and an [Anthropic API key](https://platform.claude.com/).

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install --only-shell chromium   # headless browser, about 100 MB
cp .env.example .env                 # then add your ANTHROPIC_API_KEY to .env
```

On Linux, Chromium may also need system packages: `playwright install-deps chromium`.

### Settings

Set these in `.env` or as environment variables.

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Required for Claude |
| `MERCARI_SHOPPER_MODEL` | `claude-sonnet-5-6` | Use a different model |
| `MERCARI_SHOPPER_PROVIDER` | `anthropic` | `ollama` uses a free local model, for development only |

### Libraries

| Library | Purpose |
|---|---|
| `anthropic` | Official Claude SDK, used for the Messages API and tool calling |
| `playwright` | Headless browser, because Mercari loads its listings with JavaScript |
| `pydantic` | Typed data models, and validation of tool inputs and Mercari's data |
| `python-dotenv` | Reads settings from `.env` |
| `rich` | Terminal formatting for the upcoming command-line app |

For development only: `pytest` (tests), `ruff` (linting and formatting), and `mypy` (type checking).

## Usage

Save this as `example.py` in the project folder:

```python
from mercari_shopper.agent import ShoppingAgent
from mercari_shopper.config import load_settings
from mercari_shopper.llm import MessagesApiModel
from mercari_shopper.scraper import MercariScraper
from mercari_shopper.tools import Toolbox

request = (
    "Find me Sony noise cancelling wireless earbuds in good condition "
    "under 12,000 yen, for commuting."
)

model = MessagesApiModel.from_settings(load_settings())
with MercariScraper() as mercari:
    reply = ShoppingAgent(model, Toolbox.for_source(mercari)).ask(request)

if reply.recommendations:
    for number, pick in enumerate(reply.recommendations.picks, start=1):
        item = pick.listing
        print(f"\n{number}. {item.name}: {item.price_yen:,} yen\n   {item.url}")
        for reason in pick.reasons:
            print(f"   + {reason}")
        for drawback in pick.drawbacks:
            print(f"   - {drawback}")
else:
    print(reply.message)  # a question, or why nothing fits
```

Then run it:

```bash
PYTHONPATH=src python example.py
```

In PowerShell, run `$env:PYTHONPATH = "src"` first, then `python example.py`.

This is the first pick from a real run on December 23, 2026, using the local development model. It took 84 seconds.

```text
1. SONY　WF-1000XM3　ワイヤレス　ノイズキャンセリング　イヤホン: 4,900 yen
   https://jp.mercari.com/item/m45998898740
   + This is a highly regarded noise-cancelling model (WF-1000XM3) and its low price (¥4,900) is well within your budget.
   + The seller took extra steps to ensure functionality by stating they replaced the batteries in both the earbud sides with new, genuine batteries, which is great for regular use during a commute.
   - The seller did not specify the condition of the charging case battery.
```

Things to know:
- Japanese requests work the same way. The agent is told to answer in the language of the request.
- A vague request such as "something nice" should get a question back. Call `ask` again on the same agent to answer it, or to follow up with "cheaper ones".
- If fewer than three items fit, `reply.recommendations.shortfall_reason` says why.

### Tests and evals

```bash
pip install -r requirements-dev.txt
pytest                  # offline: no API key, browser, or network needed
pytest -m live          # checks that the real Mercari site still works as expected
python -m evals         # eight graded requests on made-up listings; costs money on Claude
```

## Design Choices

```text
request -> agent.py (the loop) <-> Claude
               |
            tools/   search_mercari | get_item_details | present_recommendations
               |
           scraper.py -> headless browser -> Mercari Japan
```

**The model judges, and code enforces the facts.** Whether an item suits you is a judgement, so the model makes it. The rest is checked in code: a pick is rejected unless the agent opened it for this request, it is still on sale, and it is within the budget. Rejected picks go back to the model to fix. Names, prices, and links come from Mercari's data rather than the model's text.

**Three tools.** Search returns up to 20 short listings, so the model can compare many items cheaply. Full details are loaded only for a shortlist, with at most 8 per request to limit waiting time. Presenting recommendations is itself a tool, so that picks arrive in a structure that can be checked.

**A headless browser instead of plain HTTP requests.** Mercari's search page contains no listings in its HTML, and its API refused a simple direct request. The scraper opens public pages and reads the JSON that each page loads for itself, which avoids fragile HTML selectors. It opens one page at a time with a pause between them, and stops if Mercari blocks it. Details: [data access decision](docs/decisions/0001-mercari-data-access.md).

**Claude Sonnet.** The brief suggests Claude 3.5 Sonnet. This project defaults to Claude Sonnet 5.6, a current model in the same tier.

**Mistakes the model can fix are sent back to it.** Invalid input or a listing that has disappeared becomes an error message with advice. Problems it can't fix, such as a rejected API key, stop the run with a clear explanation. A run is limited to 15 model turns.

**Listing text is untrusted.** Sellers can write anything, including instructions aimed at an AI. The prompt treats listing text as data only, one eval tests this, and the code checks apply whatever the model was told.

**Small parts with clear boundaries.** The agent depends on interfaces for the model and for listings, not on the SDK or the browser. That lets the offline tests use scripted stand-ins, and a different shop could be added without changing the loop.

**Evals as well as tests.** Tests show that the code works, and evals show whether the agent chooses well. Eight requests cover cases such as a bargain that turns out to be one earbud, an impossible budget, and a listing with hidden instructions. They can also run on a free local model during development ([why](docs/decisions/0002-local-development-model.md)). That model is currently below the pass mark, though it passed every safety check. The evals have not yet been run on Claude.

## Potential Improvements

- **Command-line app:** live progress and follow-up questions in the terminal. This is the next step.
- **Look at photos:** wear and missing parts often show in pictures but not in the description.
- **Price context:** compare each price with recently sold items, to tell a bargain from a warning sign.
- **Faster runs:** cache listings for a short time. Pages are opened one at a time on purpose, so opening them in parallel is not planned.
- **More results:** read beyond the first page, which holds up to 120 listings.
- **Broader evals:** more cases, repeated runs, and real requests. Eight made-up cases catch regressions but do not prove quality.
- **Resilience:** Mercari's page data is undocumented and may change. A scheduled run of the live tests would show this early.
