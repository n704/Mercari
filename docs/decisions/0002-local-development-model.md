# 0002: Use a local Gemma model for development

- **Status:** accepted
- **Date:** 2026-12-23

## Context
Building the agent loop takes many model runs. Running them all on Claude costs money and needs a key, and scripted replies don't show how a real model behaves. The submission must use the OpenAI or Anthropic API.

## Decision
Claude Sonnet (`claude-sonnet-5-6`) is the default and the only supported production model. For development, `MERCARI_SHOPPER_PROVIDER=ollama` switches to `gemma4` running locally. Both use the `anthropic` SDK, because Ollama accepts Messages API requests, so there is one loop and one message format.

Whether the agent is good enough is judged only on Claude. The prompt is written for Claude, without workarounds for Gemma.

## Alternatives considered
- **Ollama's OpenAI-style API:** a second client and message format to maintain, and development would not exercise the code that ships.
- **Only scripted replies:** free and fast, and still used in the offline tests, but they can't reveal problems such as a model skipping the recommendation tool.
- **Claude for everything:** the most faithful, but costs money for every experiment.

## Consequences
- Tool schemas are expanded in place, because Gemma did not see fields behind `$ref`.
- Ollama does not enforce strict tool schemas, so our own validation is exercised more than with Claude.
- A good result on Gemma does not show that Claude will do well. The Claude evals are still needed.
- Development needs Ollama and a model download of about 10 GB. Reviewers need neither.
