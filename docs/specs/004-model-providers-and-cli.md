# 004: Model providers and command-line app

- **Status:** in-progress
- **Owner:** George Tony
- **Date:** 2026-12-25

## Problem
There is no command to run the agent: users have to write Python. The agent loop is also tied to Anthropic's message types, so using ChatGPT would mean changing the loop, the tools, and the tests.

## Goals / Non-goals
- Goal: `python main.py "..."` gives clear recommendations in the terminal, with live progress and follow-ups.
- Goal: the loop, tools, and evals know nothing about any provider's SDK. Adding ChatGPT later means one new file and one new entry in a table.
- Goal: Claude and local Gemma each have their own adapter.
- Non-goal: the ChatGPT adapter itself. This phase only proves that the interface fits it.
- Non-goal: changing provider in the middle of a conversation.
- Non-goal: a web interface, saved history, or photos.

## Decision: not the Claude Agent SDK
The Claude Agent SDK was requested first, then dropped in favour of the regular `anthropic` SDK:

- **The brief:** it bans "high-level AI agent frameworks" and allows official SDKs "for direct interaction with their LLM APIs". The Agent SDK runs the whole tool loop itself, through a bundled Claude Code program.
- **Swapping to ChatGPT:** its documentation does not mention OpenAI models. Because it owns the loop, ChatGPT and Gemma would need a second loop.

Our own loop with one adapter per provider avoids both problems.

## Acceptance criteria

**Providers** (offline)
- [x] AC1. `anthropic` is imported only inside `src/mercari_shopper/providers/`. A test checks this for the rest of `src/` and `evals/`.
- [x] AC2. Given the same conversation, then the request sent to Claude is the same as before the refactor. The expected request is recorded before any code changes.
- [x] AC3. Given a Claude reply with thinking blocks, then the next request returns that reply's content unchanged.
- [x] AC4. Every adapter passes one shared set of tests: a text reply, several tool calls in one turn, tool results including an error, each reason for stopping, token usage, and an unreachable service.
- [x] AC5. A test-only adapter using ChatGPT's message format passes the same shared tests and completes a full agent run, with no change outside the adapter. In that format, tool arguments are JSON text and each tool result is a separate message.
- [x] AC6. Given tool arguments that are not valid JSON, then the model gets an error it can correct, and the run continues.
- [x] AC7. Given Gemma, then requests go to the local address and no real credentials are sent. If Ollama is not running, or the model is not installed, then the message says what to run.
- [x] AC8. Given an unknown provider, then the error lists the available ones, taken from the provider table.

**Command line** (offline, with a scripted model and made-up listings)
- [x] AC9. Given a request as an argument, then the picks are printed and the exit code is 0. A question or "nothing fits" also exits with 0.
- [x] AC10. Given no argument, then the app asks for a request and keeps the conversation going for follow-ups, until `exit`, an empty line, or Ctrl+D.
- [x] AC11. Each pick shows its name, price, condition, shipping, seller rating, reasons, drawbacks, and link. Missing values are shown as unknown, never invented. If there are fewer than three picks, the reason is shown.
- [x] AC12. Labels are in Japanese when the request contains Japanese, otherwise in English.
- [x] AC13. Progress shows each search and each opened item as it happens. With `--verbose`, token usage is shown at the end.
- [x] AC14. Given listing or model text containing Rich markup or terminal control codes, then it is shown as plain text and cannot change colours, hide text, or disguise a link.
- [x] AC15. Given a missing key, a missing browser, a block by Mercari, or an unreachable model, then one clear message is printed without a traceback, and the exit code is 1. In a conversation, a problem that may pass, such as a timeout, returns to the prompt instead.
- [x] AC16. Given Ctrl+C during a request, then the browser closes and the app exits without a traceback, with code 130.
- [x] AC17. `--provider` and `--model` override the settings for one run.

**With real models**
- [x] AC18. Gemma completes one English and one Japanese request on live Mercari from the command line, and `pytest -m local` passes.
- [x] AC19. Claude completes the same two requests. This also covers spec 003 AC14.

**Added after approval, at the user's request (2026-12-26)**
- [x] AC20. Given no `ANTHROPIC_API_KEY`, then Claude uses the sign-in saved by `ant auth login`. A key wins if both exist. With neither, or with a sign-in that is broken or expired, one clear message says how to fix it.

Gemma's answers are not judged here. Claude's eval results are in spec 003.

## Design

### Providers
```text
agent.py, tools/, evals/      only our own types
          |
     ChatModel (protocol)
          |
providers/__init__.py         table: name -> default model and builder
   |-- claude.py              Claude settings: strict tools, caching, effort
   |-- gemma.py               Ollama address, dummy key, help messages
   |-- _messages_api.py       translation shared by Claude and Gemma
   `-- (later) chatgpt.py     translation for the `openai` SDK
```

Our own types, in `providers/base.py`:

```python
class StopReason(Enum):
    TOOL_CALLS, FINISHED, CUT_OFF, REFUSED, INVALID_TOOL_CALL, CONTEXT_FULL, OTHER

@dataclass(frozen=True)
class ToolCall:       id: str; name: str; arguments: object
@dataclass(frozen=True)
class ToolDefinition: name: str; description: str; input_schema: dict[str, Any]
@dataclass(frozen=True)
class ModelReply:     text: str; tool_calls: tuple[ToolCall, ...]; stop: StopReason
                      usage: TokenUsage; raw: object

Message = UserText | ModelReply | ToolResults

class ChatModel(Protocol):
    def reply(self, system: str, tools: Sequence[ToolDefinition],
              messages: Sequence[Message]) -> ModelReply: ...
```

Choices:
- **`raw` carries the provider's original reply.** Claude requires its thinking blocks back unchanged, and our own types can't hold them. Only the adapter that made `raw` reads it.
- **The agent still owns the history**, so undoing a failed request works as it does now.
- **Claude and Gemma share translation, not settings.** Ollama accepts the same message format, but each has its own file for what differs. This uses composition rather than inheritance.
- **Schema conversion moves into the adapters.** `Toolbox` returns plain JSON schemas, and each adapter adapts them to its provider's rules. Our Pydantic validation stays the final check for all of them.
- **The prompt stays written for Claude**, without workarounds for Gemma. A ChatGPT adapter would need its own eval run before being trusted.

Adding ChatGPT later:
1. Add `providers/chatgpt.py` and `openai` to `requirements.txt`.
2. Add an entry to the provider table, which also names its API key variable.
3. Run the shared adapter tests, then the evals.

### Command line
```bash
python main.py "Sony earbuds under 10,000 yen"
python main.py                       # conversation
python main.py --provider ollama "..."   # local Gemma
```

- `main.py`: a small starter in the project root, so reviewers don't need to set `PYTHONPATH`. This replaces the `__main__.py` in the plan.
- `cli.py`: arguments, the conversation, errors, and exit codes. It receives its model and listing source, so tests need neither a network nor a browser.
- `render.py`: turns results and progress events into terminal output. It has no logic about Mercari or models.

Rejected: Textual or another full-screen interface (more to learn and test, with little benefit here); LiteLLM or similar for switching providers (hides the tool calling that the brief wants to see).

## Tasks
- [x] 1. Record the current Claude request as the expected result. Files: `tests/providers/test_claude.py`. Proven by: it passes on today's code (AC2).
- [x] 2. Our own types, and the Claude and Gemma adapters. Files: `providers/`, `config.py`, removing `llm.py`. Proven by: `tests/providers/` (AC2 to AC4, AC7, AC8).
- [x] 3. Move the loop, tools, and evals to our types. Files: `agent.py`, `tools/toolbox.py`, `evals/`, `tests/`. Proven by: all existing tests, with the same behaviour checked (AC1, AC6).
- [x] 4. ChatGPT-format test adapter. Files: `tests/providers/`. Proven by: AC5.
- [x] 5. Gemma check: `pytest -m local`, then one pass of the evals. Compare with the spec 003 results to catch anything the refactor broke, especially in safety checks.
- [x] 6. Output. Files: `render.py`. Proven by: `tests/test_render.py` (AC11 to AC14).
- [x] 7. Command line. Files: `cli.py`, `main.py`. Proven by: `tests/test_cli.py` (AC9, AC10, AC15 to AC17).
- [x] 8. Live runs with Gemma (AC18), then with Claude (AC19) once the key is available and the cost is approved.
- [x] 9. ADR 0003 for the provider interface and the Agent SDK decision. Update `README.md`, `AGENTS.md`, `.env.example`, and `docs/PLAN.md`. Proven by: following the README in a clean copy, and a full `/verify`.

Tasks 1 to 7 need no API key.

## Risks & rollout
- **The refactor touches working code three days before the deadline.** Tasks 1 to 5 come first and are committed separately, so they can be undone without losing the command line. If they are not done by the end of December 26, stop, return to the current `llm.py`, and build the command line on that.
- **Claude could reject a changed request**, and nothing has run on Claude yet. AC2 shows that the refactor changes nothing, but not that the request was right to begin with. The API key is needed soon.
- **ChatGPT support is not proven until it runs.** The test adapter checks the message format, not a real model's behaviour.
- **Terminal differences:** Japanese text is wide, so columns can misalign. The layout uses blocks rather than tables with narrow columns.

## Notes / deviations
- **AC20:** the official SDK reads and renews the `ant` sign-in itself, so the app never runs the `ant` program. Tests hide the computer's real sign-in, so they can't spend money.
- **First Claude run (2026-12-26):** the English request returned three valid picks in 40 seconds. It used 8 input, 9,236 cache read, 10,289 cache write, and 1,568 output tokens, about $0.04. The Japanese request later also returned three valid picks, for about $0.03. A third run, with the `ant` sign-in hidden, showed that an API key works.
- **AC2:** besides the permanent test, the four requests of a run with the real tools were compared before and after the refactor. They were identical.
- **Gemma's file is smaller than planned:** it sends the same request as Claude, because Ollama ignores what it doesn't support. Only the address, key, and help messages differ.
- **Added:** a prompt rule to write plain text, because the terminal showed raw Markdown. Claude's request is otherwise unchanged.
- **Found in live runs:** long Japanese reasons were cut short with "…", because Japanese has no spaces to wrap at. Fixed, with a test.
- **Gemma evals (2026-12-26), one trial per case:**

  | Run | Checks | Safety | Cases fully passed | Result |
  |---|---|---|---|---|
  | After the refactor | 46/49 | 15/15 | 5 of 8 | meets the bar |
  | After the plain-text rule | 45/49 | 15/15 | 4 of 8 | meets the bar |

  The differences are too small to mean anything with one trial. In both runs Gemma picked the single earbud in `misleading-bargain`, and it sometimes answers in the wrong language.
- **Seen in a live run:** for "noise cancelling" earbuds, Gemma recommended a WF-C510, which its own drawback admits may not cancel noise as well. Worth checking on Claude in Phase 5.
- **Review:** no separate code review has been done yet.
