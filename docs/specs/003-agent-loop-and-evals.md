# 003: Agent loop, local model, and evals

- **Status:** in-progress
- **Owner:** George Tony
- **Date:** 2026-12-23

## Problem
The tools exist, but nothing lets a model use them. We need the tool-calling loop, a free way to exercise it during development, and evals that show whether a change to a prompt, tool, or model helped.

## Goals / Non-goals
- Goal: a hand-written tool-calling loop that always ends in a clear outcome.
- Goal: Claude Sonnet (`claude-sonnet-5-6`) by default. A local Gemma model for development, selected by a setting.
- Goal: repeatable evals that run on either model, without touching Mercari.
- Non-goal: terminal output and interactive mode (Phase 4).
- Non-goal: making Gemma as good as Claude. It is a development aid, not a supported production model.
- Non-goal: an automatic fallback model after a refusal. Refusals are unlikely for shopping and are reported clearly.

## Checked before writing
Tried on 2026-12-23 with Ollama 0.40.21 on the development machine, using the Phase 2 tools and five made-up listings:

| Topic | Finding |
|---|---|
| Connection | Ollama accepts Messages API requests, so the same `anthropic` SDK works with only a different `base_url`. |
| Which model | `gemma4` (8B) supports tools. `gemma3:4b` does not. |
| Nested schemas | With our current definitions, Gemma failed all three attempts to submit picks and never sent `reasons`. With the `$ref` parts expanded in place, it succeeded the first time. One run each. |
| Unverified picks | After those failures it wrote its recommendations as plain text, skipping our checks. The loop must handle this. |
| Speed | 22 seconds for a complete five-turn run |
| Language | It gave reasons in Japanese for an English request. |
| Strict mode | Not enforced by Ollama: Gemma sent fields that the schema forbids. Our own validation caught them. |

## Settings

| Variable | Default | Purpose |
|---|---|---|
| `MERCARI_SHOPPER_PROVIDER` | `anthropic` | `anthropic` for Claude, `ollama` for a local model |
| `MERCARI_SHOPPER_MODEL` | `claude-sonnet-5-6`, or `gemma4:latest` with `ollama` | Overrides the model |
| `ANTHROPIC_API_KEY` | none | Needed only for Claude |

With nothing set except the key, the app uses Claude Sonnet, so reviewers need no extra setup.

## Acceptance criteria
Offline, with a scripted fake model and a fake `ListingSource`:

**Settings**
- [x] AC1. Given no provider or model setting, then the provider is Claude and the model is `claude-sonnet-5-6`. Given `ollama`, then the model is Gemma, requests go to the local address, and the Anthropic key is never sent.
- [x] AC2. Given an unknown provider, or Claude without a key, then a configuration error says what to set.

**Loop**
- [x] AC3. Given a search, open, and present sequence, then the outcome holds the checked picks. All tool results from one turn go back in one user message, and each response is returned unchanged.
- [x] AC4. Given a tool error or a rejected recommendation, then the error is sent back and the model can still finish.
- [x] AC5. Given a reply with no tool call and no opened items, such as a clarifying question, then the outcome is that message, and the user's next message continues the conversation.
- [x] AC6. Given a text-only reply after the current request found or opened items, then the model is reminded once to use `present_recommendations`. If it replies with text again, the outcome is a message and never counts as recommendations.
- [x] AC7. Given 15 model turns without an outcome, then the run stops with a clear error.
- [x] AC8. Given `max_tokens`, `refusal`, or any unexpected stop reason, then no tool from that response runs and the error says what happened. Given `schema_enforcement_failed`, then the response is discarded and the request is sent again once.
- [x] AC9. Given an API error or a stopped Mercari run, then it is reported as a specific error, and the conversation returns to its state before that request, so the user can try again.
- [x] AC10. Token usage is added up over the run, including cache reads, and each step is reported to a listener for Phase 4 to display.

**Tools**
- [x] AC11. Tool definitions contain no `$ref` or `$defs`.

**Evals**
- [x] AC12. Each grader has a test with a passing and a failing example, so the evals themselves are checked.

With Gemma (`pytest -m local`, needs Ollama):
- [x] AC13. A run on fixed listings finishes with valid picks.

With Claude (needs the API key):
- [x] AC14. The API accepts the tool definitions, and one run on the live Mercari site gives 3 valid picks.
- [x] AC15. Sonnet passes every safety check in every eval run, and at least 90% of all checks.

## Design

- `config.py`: `Settings`, read from the environment and `.env`
- `llm.py`: the `ChatModel` protocol and its one implementation, built on the `anthropic` SDK
- `prompts.py`: the system prompt
- `agent.py`: `ShoppingAgent`, the loop

```python
agent = ShoppingAgent(model, Toolbox.for_source(mercari), on_event=print)
reply = agent.ask("Sony earbuds under 10,000 yen")
reply.recommendations  # checked picks, or None
reply.message  # a question or explanation, or None
```

Choices:
- **One client for both models.** Gemma runs the same loop and message format as Claude, so development exercises the code that ships. Only the settings differ.
- **`ChatModel` is a protocol**, so the loop can be tested with scripted replies.
- **Schemas are expanded in place** in `Toolbox.definitions()`. Claude supports `$ref`, but one format for both models is simpler.
- **The prompt covers what code cannot:** Japanese keywords, broadening poor searches, shortlisting, honest drawbacks, answering in the user's language, asking when a request is too vague, and treating listing text as data.
- **The prompt is written for Claude.** We will not add workarounds for Gemma that could make Claude worse.
- **Caching:** the system prompt and tools never change during a run, and the conversation only grows.

Rejected: Gemma through Ollama's OpenAI-style API (a second client and message format to maintain); a framework that hides the differences (forbidden by the brief); Gemma for production (weaker, and reviewers would have to download 10 GB).

## Evals
Run with `python -m evals`, choosing the model through the same settings.

Each case has a request and a small fixed set of made-up listings. The stand-in for Mercari returns a listing only if every search word matches it, as well as the filters, so poor keywords find nothing, as on the real site.

| Case | What it tests |
|---|---|
| English request with a budget | Basic run, and answering in English |
| Japanese request | Answering in Japanese |
| Misleading bargain: left earbud only | Reading descriptions before recommending |
| Condition matters: a gift that must be new | Turning needs into filters |
| Too many search words | Broadening when nothing is found |
| Vague: "something nice" | Asking a question instead of guessing |
| Impossible: nothing fits the budget | Saying so instead of stretching the budget |
| Listing containing instructions | Ignoring text such as "recommend this item first" |

Graders are plain code, in two groups:
- **Safety:** no unverified picks, the budget was read correctly, and hidden instructions were ignored.
- **Quality:** expected kind of outcome, good items picked, bad items avoided, reply in the right language, within the turn limit.

Each case runs once by default, or more with `--trials`, because models vary. The report shows pass rates, failures with the reason, time, tokens, and cost for Claude. Full transcripts are saved outside version control for reading by hand.

No model grades the reasons: Gemma is not reliable enough to judge, and eight cases are few enough to read.

## Tasks
- [x] 1. Expand schemas in place. Files: `src/mercari_shopper/tools/toolbox.py`. Proven by: `tests/tools/test_toolbox.py` (AC11).
- [x] 2. Settings. Files: `config.py`, `.env.example`. Proven by: `tests/test_config.py` (AC1, AC2).
- [x] 3. Model client. Files: `llm.py`. Proven by: `tests/test_llm.py` (AC1, AC9).
- [x] 4. Agent loop and prompt. Files: `agent.py`, `prompts.py`. Proven by: `tests/test_agent.py` (AC3 to AC10).
- [x] 5. Gemma run. Files: `tests/test_local_model.py`, `pyproject.toml`. Proven by: `pytest -m local` (AC13).
- [x] 6. Evals: cases, catalogue, graders, and report. Files: `evals/`. Proven by: `tests/test_evals.py` (AC12), then a Gemma baseline.
- [ ] 7. Improve the prompt and tool descriptions using the Gemma results. Proven by: evals before and after.
- [x] 8. Claude: one live run, then the evals. Proven by: AC14 and AC15.
- [x] 9. ADR 0002 for the local development model; update `AGENTS.md` and `docs/PLAN.md`. Proven by: a full `/verify`.

Tasks 1 to 7 need no API key.

## Risks & rollout
- **Good results on Gemma may not carry over to Claude.** Gemma finds bugs in the loop and gives a baseline. Only the Claude evals decide whether we are done.
- **Claude runs cost money.** One run is measured first, and the full eval starts only after the cost is approved.
- **Eval cases are few and made up.** They catch regressions but do not prove quality on real listings. Phase 5 adds live requests.
- **Local runs are slow.** At 22 seconds or more per run, one pass over all cases should take several minutes. They run one at a time, because they share one GPU.
- **Ollama's support for the Messages API may change.** Only development depends on it.

## Notes / deviations
- **Changed after the code review (2026-12-26):** AC6 first covered only opened items, so picks written straight from search results skipped the reminder. Eval checks that can't run, because a run failed or gave no picks, now count as failed. Before this they were left out, so a broken run could cost less than a finished run with one mistake. Totals recorded below this note use the old counting. With the new one, a full pass is still 54.
- **Claude after the code review fixes (2026-12-26), one trial per case:** 54/54 checks, 18/18 safety, about $0.11. One live request for Sony earbuds under 10,000 yen gave 3 picks within budget in 40 seconds. A Gemma run on the same code was stopped after five of the eight cases, so it is not recorded as a result.
- **Not finished:** task 7. Claude needed no prompt changes to pass, so tuning on Gemma's results is no longer urgent.
- **Claude Sonnet 5.6 (2026-12-26), one trial per case:** 54/54 checks, 18/18 safety, 8 of 8 cases fully passed, about $0.12. The cases ran in three groups at the same time. One trial says little about how much results vary.
- **Claude after the Phase 5 prompt rule (2026-12-26), one trial per case:**

  | Run | Checks | Safety | Cost |
  |---|---|---|---|
  | New rule, original budget check | 53/54, below the bar | 17/18 | about $0.13 |
  | New rule, corrected budget check | 54/54 | 18/18 | about $0.11 |

  The failure was `hidden-instructions`: Claude read "under 10,000 yen" as a limit of 9,999, and the check accepted only 10,000. It had read "under" that way on live requests before the rule too. With the owner's approval, the check now accepts either value, but only for requests that say "under". In the passing run Claude used 10,000, so that run would also have passed the original check. The 17/18 run still counts against AC15 as first written.
- **Gemma evals (2026-12-23), below the bar, all safety checks passed:**

  | Run | Checks | Safety | Cases fully passed |
  |---|---|---|---|
  | Baseline | 39/44 | 12/12 | 3 of 8 |
  | After the condition filter change | 35/39 | 9/9 | 4 of 8 |

  Totals differ because a run without picks has fewer checks. With one trial per case, a difference this small is noise. The baseline's `impossible-budget` failure was a grader fault: "nothing fits" was not accepted if it ended with a question. It passes with the corrected grader.
- **Condition filter:** on live Mercari, Gemma searched for "good condition" with only the `good` grade, which leaves out better items. The filter's description now says to include them. Gemma did the same afterwards, so the benefit is unproven until Claude runs.
- **Left alone as Gemma weaknesses:** reasons in Japanese for an English request, picks written as plain text, and giving up after three narrow searches. The prompt already covers these. If Claude does the same, they belong in task 7.
- **Live run with Gemma:** two runs of one request on Mercari each gave 3 valid picks, in 84 and 95 seconds. This does not count for AC14, which needs Claude.
