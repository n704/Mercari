# Mercari Japan AI Shopper

## Overview

Describe what you want in plain English or Japanese, and this agent searches [Mercari Japan](https://jp.mercari.com), reads the most promising listings, and recommends the best three with reasons and drawbacks.

1. **Understands the request:** item, budget, condition, and intended use.
2. **Searches Mercari** with Japanese keywords and filters, and tries again if the results are poor.
3. **Opens a shortlist** to read each description, condition, shipping time, and seller rating.
4. **Recommends up to three items.** Code checks every pick before you see it.

The model decides what to do through tool calling, in a loop written by hand on the official Anthropic SDK. No agent framework is used.

> **Status:** the app works end to end on live Mercari in English and Japanese, and Claude Sonnet 5.6 passed all eight evals on December 26, 2026.

## Setup

### What you need

- **Python 3.10 or later.** Check with `python3 --version` (Windows: `python --version`).
- **An Anthropic API key** with credit, from the [Claude Console](https://platform.claude.com/). In the test runs, one shopping request cost about $0.03 to $0.07. To try the app without a key, see [Running on a local model](#running-on-a-local-model).
- **An internet connection** that can open [jp.mercari.com](https://jp.mercari.com).

Run every command below in the project folder, the one that contains `main.py`.

### 1. Get the code

Unzip the project, or clone it:

```bash
git clone https://github.com/n704/Mercari.git
cd Mercari
```

### 2. Create a virtual environment

This keeps the project's libraries separate from the rest of your computer.

macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Your prompt should now start with `(.venv)`. Activate the environment again whenever you open a new terminal.

### 3. Install the libraries and the browser

```bash
pip install -r requirements.txt
playwright install --only-shell chromium
```

The second command downloads a headless browser of about 100 MB, which the app uses to read Mercari's pages. On Linux, it may also need system packages: `playwright install-deps chromium`.

### 4. Add your API key

```bash
cp .env.example .env          # Windows: copy .env.example .env
```

Open `.env` in a text editor and put your key after the equals sign, with no spaces:

```text
ANTHROPIC_API_KEY=your-key-here
```

Git ignores `.env`, so your key won't be committed.

### 5. Run it

```bash
python main.py "Sony earbuds under 10,000 yen"
```

You should see search progress within a few seconds, and up to three picks after about a minute. If not, see [Troubleshooting](#troubleshooting).

### Settings

Only the API key is required. Set these in `.env` or as environment variables, which win over the file.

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
| `rich` | Terminal formatting for progress and results |

For development only: `pytest` (tests), `ruff` (linting and formatting), and `mypy` (type checking).

## Usage

### Ask for one thing

Put the request in quotes, in English or Japanese:

```bash
python main.py "Sony noise cancelling earbuds under 12,000 yen, for commuting"
python main.py "任天堂スイッチの本体を2万5千円以内で探しています"
```

The more you say about budget, condition, and what the item is for, the better the picks can match. For example, "must be unused, it's a gift" rules out second-hand items.

### Have a conversation

Leave out the request. You can then answer the agent's questions and refine the results:

```text
$ python main.py
What are you looking for on Mercari? Ask in English or Japanese.
Leave the line empty to quit.

> Levi's 501 jeans, waist 32, under 6,000 yen
  (progress and picks)

> Any cheaper ones in black?
  (a new search that remembers the first request)
```

### Options

| Option | Effect |
|---|---|
| `--provider ollama` | Use a local Gemma model instead of Claude, for development |
| `--model NAME` | Use a different model |
| `--verbose` | Also show token usage |
| `--help` | List the options |

To save the picks to a file, add `> picks.txt`. Progress still appears on screen.

### What you will see

This is the progress and the first of three picks from a real run of the first example on December 26, 2026, on Claude Sonnet 5.6:

```text
  Searching: ソニー ワイヤレスイヤホン ノイズキャンセリング
    20 results
  Searching: SONY WF-1000XM4
    20 results
  Checked: 【新品電池】SONY WF-1000XM4 プラチナシルバー (¥8,100)
  Checked: 【美品】SONY WF-1000XM4 ワイヤレスイヤホン 動作確認済 (¥9,000)
  Checked: SONY WF-1000XM4 ブラック (¥10,000)
  Checked: SONYの完全ワイヤレスノイズキャンセリングイヤホン「WF-1000XM4」 (¥9,500)
  Checked: SONY ワイヤレスイヤホン WF-C710N ブラック (¥7,950)
  Checked: SONY ソニー WF-C710N ワイヤレスイヤホン 本体 ホワイト (¥8,000)

Top picks

1. 【新品電池】SONY WF-1000XM4 プラチナシルバー
   ¥8,100
   Condition: no noticeable scratches or stains
   Shipping: included, ships in 1~2 days
   Seller: ★ 5.0 (483 reviews)
   Why it fits:
     + WF-1000XM4, a high-end Sony noise cancelling model, well under your
       budget with shipping included.
     + The seller says both earbud batteries were replaced with new Z55H cells,
       which matters for daily commuting.
     + Mic, touch and IR sensors, sound, charging and wireless charging are
       listed as checked. Seller rating is 5.0 from 483 reviews.
   Keep in mind:
     - The battery swap is not described as a Sony repair. I would not count on
       the original water resistance, so take care in rain.
     - The description does not list the included accessories (case, ear tips,
       box). Check the photos.
     - Platinum silver. The seller asks buyers not to request discounts.
   https://jp.mercari.com/item/m87857104349
```

How to read it:
- **Searching** and **Checked** are the agent's steps: the keywords it tried, and the listings it opened and read.
- **Price, condition, shipping, seller, and link** come straight from Mercari's data.
- **Why it fits** and **Keep in mind** are the model's judgement, based on the listing. Check the listing and its photos before you buy.

Things to know:
- Expect a run to take about a minute, because Mercari pages are opened one at a time.
- The app's labels follow the language of your request, and the model is told to answer in it.
- A vague request such as "something nice" should get a question back. Start a conversation to answer it.
- If fewer than three items fit, the agent says why.
- The app only reads public pages. It never logs in, buys, or messages a seller.
- Press Ctrl+C to stop.

### Troubleshooting

| Message or problem | What to do |
|---|---|
| `ANTHROPIC_API_KEY is not set` | Repeat [step 4](#4-add-your-api-key). The file must be named `.env` and be in the project folder. |
| `The API key was rejected` | Check for a missing character or extra space in `.env`. An `ANTHROPIC_API_KEY` already set in your terminal wins over the file. |
| `The model service refused the request` | Read the rest of the message. It may be about your account, such as having no credit. |
| `Could not start Chromium` | Run `playwright install --only-shell chromium`. On Linux, also run `playwright install-deps chromium`. |
| `ModuleNotFoundError` | Activate the virtual environment ([step 2](#2-create-a-virtual-environment)), then repeat [step 3](#3-install-the-libraries-and-the-browser). |
| `Mercari took too long to answer` | Try again, and check that jp.mercari.com opens in your browser. |
| `Mercari refused the request` | Wait before trying again. The app stops on purpose and does not work around a block. |
| PowerShell won't run `Activate.ps1` | Run `Set-ExecutionPolicy -Scope Process RemoteSigned`, then activate again. This lasts until you close the window. |

### Running on a local model

This is free and needs no API key, but the results are less reliable than Claude's. Install and start [Ollama](https://ollama.com), then:

```bash
ollama pull gemma4        # about 10 GB
python main.py --provider ollama "Sony earbuds under 10,000 yen"
```

### Tests and evals

```bash
pip install -r requirements-dev.txt
pytest                  # offline: no API key or internet, only the browser from step 3
pytest -m live          # checks that the real Mercari site still works as expected
python -m evals         # eight graded requests on made-up listings; costs money on Claude
```

## Design Choices

```text
request -> cli.py -> agent.py (the loop) <-> providers/ -> Claude, or local Gemma
                        |
                     tools/   search_mercari | get_item_details | present_recommendations
                        |
                    scraper.py -> headless browser -> Mercari Japan
```

### Main design decisions

| Decision | Alternatives considered | Why | Trade-off |
|---|---|---|---|
| Write the tool-calling loop by hand | An agent framework, or the Claude Agent SDK | The brief bans high-level agent frameworks and asks for tool calling. The Agent SDK runs the loop itself, which comes close to that ban. | We handle stop reasons, errors, and limits ourselves |
| Read Mercari through a headless browser | Plain HTTP with an HTML parser, calling Mercari's API directly, or CSS selectors | The HTML holds no listings, a simple API call was refused, and selectors break easily | Slower, and needs a browser download of about 100 MB |
| Search first, then open a shortlist | One tool that searches and opens everything | The model compares many items cheaply and reads only the best ones | An item it doesn't open can't be recommended |
| Check picks in code before showing them | Trusting the model's final text | Prices and links can't be invented, and sold or over-budget items are rejected | An extra step when a pick is rejected |
| Put each model provider behind one interface | Using Anthropic's types everywhere, or a library such as LiteLLM | Another model needs one adapter, and the tool calling stays visible | A little more code |
| Use Claude Sonnet, with local Gemma for development | Claude for everything, or only scripted replies | Experiments are free, and still show how a real model behaves | Good results on Gemma don't prove anything about Claude |
| Grade the evals with code | Another model as the judge | Results are repeatable and cost nothing to grade | The quality of the written reasons must be judged by hand |

The full reasoning is in [docs/decisions](docs/decisions/) and the [specs](docs/specs/).

### In more detail

**The model judges, and code enforces the facts.** Whether an item suits you is a judgement, so the model makes it. The rest is checked in code: a pick is rejected unless the agent opened it for this request, it is still on sale, and it is within the budget. Rejected picks go back to the model to fix. Names, prices, and links come from Mercari's data rather than the model's text.

**Three tools.** Search returns up to 20 short listings, so the model can compare many items cheaply. Full details are loaded only for a shortlist, with at most 8 per request to limit waiting time. Presenting recommendations is itself a tool, so that picks arrive in a structure that can be checked.

**A headless browser instead of plain HTTP requests.** Mercari's search page contains no listings in its HTML, and its API refused a simple direct request. The scraper opens public pages and reads the JSON that each page loads for itself, which avoids fragile HTML selectors. It opens one page at a time with a pause between them, and stops if Mercari blocks it. Details: [data access decision](docs/decisions/0001-mercari-data-access.md).

**Claude Sonnet.** The brief suggests Claude 3.5 Sonnet. This project defaults to Claude Sonnet 5.6, a current model in the same tier.

**Mistakes the model can fix are sent back to it.** Invalid input or a listing that has disappeared becomes an error message with advice. Problems it can't fix, such as a rejected API key, stop the run with a clear explanation. A run is limited to 15 model turns.

**Listing text is untrusted.** Sellers can write anything, including instructions aimed at an AI. The prompt treats listing text as data only, one eval tests this, and the code checks apply whatever the model was told. The terminal output also removes hidden control codes, which could otherwise disguise a link.

**Replaceable models.** The loop uses its own message types, and each provider has one adapter file that translates them. Claude and Gemma work today. ChatGPT could be added with one more adapter and no change to the loop or tools: a test-only adapter in its message format already passes the same tests. Details: [provider decision](docs/decisions/0003-model-providers.md).

**Small parts with clear boundaries.** The agent depends on interfaces for the model and for listings, not on an SDK or the browser. That lets the offline tests use scripted stand-ins, and a different shop could be added without changing the loop.

**Evals as well as tests.** Tests show that the code works, and evals show whether the agent chooses well. Eight requests cover cases such as a bargain that turns out to be one earbud, an impossible budget, and a listing with hidden instructions. In the latest run on December 26, 2026, Claude Sonnet 5.6 passed all 54 checks for about $0.11. An earlier run that day passed 53: the agent read "under 10,000 yen" as at most ¥9,999, and the check accepted only ¥10,000. Both are fair readings, so the check now accepts either. The evals can also run on a free local model during development ([why](docs/decisions/0002-local-development-model.md)), which passed 45 of 49 in a run on the same day. That Gemma run was before the final code review fixes. Its total is lower because checks that could not run were left out then; they now count as failed. Results can vary from run to run.

**Tried on real listings.** Made-up listings are tidier than real ones, so Claude also handled eight requests on live Mercari, in English and Japanese, plus one follow-up. Every pick was on sale and within budget. It asked a question when the request was vague, and recommended nothing when only boxes and parts fit the budget. Reading the picks by hand found two poor ones: a rain suit with peeling seam tape and a Switch with a broken button. The agent had mentioned both faults but recommended the items anyway. The prompt now says to leave out items with a fault that affects their use, and repeat runs rejected both. Two weaknesses remain: the agent can rank an uncertain match above a confirmed one, and it doesn't always read "under" a price the same way.

## AI-Assisted Workflow

This project was built with Claude Code, and the files that guided it are included.

1. **Plan:** the work was split into phases, each with a condition for being done ([plan](docs/PLAN.md)).
2. **Specify:** the four coding phases each began with a short spec with testable criteria, approved by a person before any code was written ([specs](docs/specs/)). Larger decisions are recorded with their reasons ([decisions](docs/decisions/)).
3. **Build and check:** after each step, the AI ran formatting, lint, type checks, and tests.
4. **Judge by results:** evals and live requests led to changes in the prompt, as described above. A final AI code review of the whole project found nine problems, all fixed and most covered by new tests.

[AGENTS.md](AGENTS.md) holds the standing rules for the AI, such as no agent frameworks, no working around a Mercari block, and never weakening a test to make it pass. The `.claude/` folder holds the reusable steps, reviewer and test-writer roles, and permissions, which stop the AI from reading `.env`.

## Potential Improvements

- **ChatGPT support:** add the adapter, then run the evals on it.
- **Look at photos:** wear and missing parts often show in pictures but not in the description.
- **Price context:** compare each price with recently sold items, to tell a bargain from a warning sign.
- **Faster runs:** cache listings for a short time. Pages are opened one at a time on purpose, so opening them in parallel is not planned.
- **More results:** read beyond the first page, which holds up to 120 listings.
- **Broader evals:** more cases, repeated runs, and real requests. Eight made-up cases catch regressions but do not prove quality.
- **Resilience:** Mercari's page data is undocumented and may change. A scheduled run of the live tests would show this early.
