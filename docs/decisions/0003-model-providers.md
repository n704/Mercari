# 0003: Put model providers behind our own interface

- **Status:** accepted
- **Date:** 2026-12-26

## Context
The agent should run on Claude, on a local Gemma model during development, and possibly on ChatGPT later. The first version of the loop used Anthropic's message types directly, so another provider would have meant changing the loop, the tools, and the evals.

The Claude Agent SDK was also considered. The brief bans "high-level AI agent frameworks" and allows official SDKs "for direct interaction with their LLM APIs".

## Decision
The agent uses its own small set of types and one protocol, `ChatModel`, in `providers/base.py`. Each provider has an adapter that translates to its API, and a table in `providers/__init__.py` lists them. Only adapters may import a provider's SDK, which a test enforces.

Each reply carries the provider's original message in `raw`, so an adapter can send it back unchanged. Claude requires this for its thinking blocks.

## Alternatives considered
- **Claude Agent SDK:** it runs the tool loop itself, through a bundled Claude Code program. That comes close to what the brief bans, and its documentation does not mention OpenAI models.
- **LiteLLM or a similar library:** hides the tool calling that the brief wants to see.
- **Ollama's OpenAI-style API as the common format:** loses Claude features such as thinking blocks and prompt caching.

## Consequences
- Adding ChatGPT means one adapter, one table entry, and the `openai` package. Every adapter must pass the same tests, in `tests/providers/test_adapters.py`.
- A test-only adapter in ChatGPT's format shows that the interface fits. It has never talked to a real ChatGPT model.
- The prompt is written for Claude, so another model needs its own eval run before it can be trusted.
- A conversation can't move from one provider to another.
