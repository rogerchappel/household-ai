# Context management

Local models have a finite context window. Every request may include the system
prompt, conversation history, files, retrieved knowledge, tool definitions,
tool results, and the requested response. A large advertised window is useful
only when the runtime has enough memory and prompt-processing speed to serve it.

## Three different limits

Keep these distinct:

1. **Runtime context** — the total context allocated by the inference server.
2. **Per-request or per-slot context** — the usable share when the server runs
   concurrent slots.
3. **Client payload** — what Open WebUI, OpenCode, or another client sends before
   the user types a meaningful message.

A coding client with large agent instructions and loaded skills can exceed a
small context window on its first request. Repeated client-side compaction cannot
reliably rescue a fixed initial prompt that is already too large.

## Enable Open WebUI compaction

Open WebUI includes server-side context compaction. In the current interface:

1. open **Settings > Admin > Experience > Interface**;
2. enable **Context Compaction**;
3. choose a reliable task model for summaries;
4. set the threshold below the model's measured per-request context;
5. keep a useful share of recent messages verbatim; and
6. optionally provide a neutral summary prompt that preserves decisions,
   unresolved questions, sources, and safety constraints.

The feature summarizes older turns for the request while keeping the displayed
chat stored in full. The `/compact` chat command requests compaction immediately.

For a measured 64K per-slot window, a starting threshold around 45K–50K leaves
room for system instructions, search results, retrieval, tool schemas, and the
reply. Measure the real prompt size and lower it if tool-heavy turns still
overflow.

Background task settings are separate from ordinary model defaults. Confirm the
task model and its context are suitable for summaries, titles, search queries,
and other background work.

Use either the built-in feature or the household filter below, not both.

## Household context compactor filter

[`deploy/openwebui/household_context_compactor.py`](../deploy/openwebui/household_context_compactor.py)
is an Open WebUI filter function for slow local hardware, where re-summarising
a long chat on every message is not practical. It:

- leaves a chat untouched until it passes `trigger_tokens`;
- keeps roughly `recent_token_budget` tokens of recent turns verbatim and
  replaces older turns with one summary;
- caches each summary and extends it with only the newer turns, so most
  messages cost no extra model call;
- never summarises the newest user message, and never leaves a tool result
  separated from the call that requested it;
- on Open WebUI 0.11 and later, also runs before each tool-call follow-up
  request, so knowledge or web results from earlier turns can be compacted; and
- on any error, logs the error type only (never chat text) and sends the
  original history.

Install it:

1. open **Admin Panel > Functions**, create a function, and paste the file;
2. save it, then enable it and mark it **Global** (or attach it to selected
   models under **Workspace > Models > Filters**);
3. open its valves and set `summary_model` to your promoted model alias; and
4. size `trigger_tokens` from the measured **per-slot** context, not the total.

Starting valves for a 128K single-slot window:

| Valve | Value | Notes |
| --- | --- | --- |
| `trigger_tokens` | `48000` | Compaction starts here. Lower it for a 32K or 64K slot. |
| `recent_token_budget` | `16000` | Recent turns kept verbatim. |
| `summary_max_tokens` | `900` | Length of each summary. |
| `chunk_characters` | `60000` | About 13K tokens of history per summary call. |
| `request_timeout_seconds` | `300` | Per summary call. |

Token counts are estimated at about 3.2 characters per token, so keep a margin.

Measured on the reference Ubuntu node (35B-A3B MoE, Radeon 780M, about 300
prompt tokens/s): a chat estimated at 167K tokens compacted to about 5K in
roughly 16 minutes the first time, and the repeat request reused the cached
summary instantly. A chat that grows from empty pays this cost in small steps:
about 3 minutes at the first threshold, then 1–2 minutes roughly every 30K
tokens. Existing very long chats are better restarted than compacted.

The cache lives in memory, so restarting Open WebUI or editing the function
causes one full summary on the next long request. Check failures with:

```bash
docker logs household-ai-web 2>&1 | grep household_context_compactor
```

Validate changes to the filter offline:

```bash
python3 scripts/validate-context-compactor.py
```

## Compaction is a relief valve

Compaction is not a hard token cap. A single enormous message or attachment may
still exceed the model window before there is a safe conversational cut point.
Use upload limits, retrieval, a purpose-built filter, or a larger context for
that case.

The same applies to knowledge-base search inside a single reply. With native
function calling, a model can call knowledge search several times in one turn;
each call returns up to the reranker's top-k chunks. If one reply's results
approach the window, lower the retrieval top-k or chunk size.

Summaries are lossy. Do not rely on chat history as the only record of passwords,
medical instructions, legal decisions, commitments, or operational runbooks.

## Avoid empty post-tool responses

A turn that shows compaction or web searches but no final answer is incomplete.
Test and monitor the complete loop:

1. the model requests a permitted tool;
2. the tool returns bounded results;
3. results fit inside the remaining context;
4. the model receives the tool result; and
5. the model emits a final user-facing answer with citations where applicable.

If the last step is missing, inspect service logs for request size, timeout,
stop reason, tool-call loop, and upstream HTTP status. During privacy-sensitive
debugging, use timestamps, request IDs, token counts, status codes, and duration;
do not collect prompt text, tool content, or conversation bodies.

Common corrections are:

- lower the compaction threshold;
- reduce search result count or retrieved chunk size;
- use a faster, reliable task model for compaction;
- reserve more generation tokens;
- ensure the base model supports the selected tool-calling mode;
- cap tool iterations and total request duration; and
- start a new chat when a single oversized turn cannot be compacted safely.

## Acceptance test

Before promoting a context configuration:

1. measure idle memory at the intended context and concurrency;
2. send the coding client's real initial prompt;
3. run a long multi-turn chat past the compaction threshold;
4. run a web-search turn after compaction;
5. confirm the final answer is present and cited;
6. run two concurrent requests when two slots are promised; and
7. record latency, peak memory, swap, errors, and whether key facts survived the
   summary.

See [model promotion](model-promotion.md) for the settings that must be frozen
after acceptance. Open WebUI's current behaviour is documented in its
[official context-management guide](https://docs.openwebui.com/getting-started/essentials/#context-management).
