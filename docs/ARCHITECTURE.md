# Architecture

NoirAgent keeps a small generic core and puts everything domain-specific in a swappable demo.

```
noir_agent/
  core/
    agent.py      Agent + AgentLimits + CancelToken: the execution loop
    tools.py      Tool, ToolRegistry, execute_tool_call: schemas, permissions, timeouts, untrusted wrapping
    pruner.py     prune_messages: context budget management
    usage.py      UsageTracker and cost estimation
    state.py      RunState: thread-safe status, events and usage for the UI
    watchdog.py   Watchdog: stall detection
    runner.py     AgentRunner: background run, watchdog, recovery, cancel, shutdown
    timeouts.py   call_with_timeout: bounded, cancellable calls
    types.py      message blocks, Usage, LLMResponse, ToolResult
  providers/      base.Provider protocol, mock, anthropic_provider (optional), registry
  demo/           market (simulation), tools (example tool definitions), prompts
  web/            app.create_app, security helpers, templates, static
  config.py       Settings from NOIR_* environment variables
  factory.py      builds a runner from Settings
  cli.py          `noir-agent serve` / `noir-agent demo`
```

```mermaid
sequenceDiagram
    participant UI as Web UI / CLI
    participant R as AgentRunner
    participant A as Agent
    participant P as Provider
    participant T as ToolRegistry
    UI->>R: start(task)
    R->>A: run(task)
    loop until final answer or a limit
        A->>A: check cancel / time / token budget
        A->>A: prune context
        A->>P: complete(system, messages, tool schemas)
        P-->>A: text + tool_use blocks, usage
        par each tool call (parallel)
            A->>T: execute (permission, schema, timeout)
            T-->>A: untrusted-wrapped result
        end
        A->>A: append tool_result message
    end
    A-->>R: status (completed / failed / cancelled / stalled / limit_reached)
    R-->>UI: events and final state (polled)
```

## The loop (`core/agent.py`)

Each iteration:

1. **Stop checks:** cancellation, runtime limit, token budget.
2. **Prune** the conversation to the context budget (`core/pruner.py`).
3. **Ask the provider** with a timeout. A cancel or a timeout abandons the call. A retryable `ProviderError` is retried once.
4. **Record usage** and append the assistant message.
5. If there are no tool calls the run is **completed**. Otherwise the tool-call limit is checked and the calls run in parallel (a thread pool, bounded by `max_parallel_tools`). Results are appended as one `tool_result` message in call order.

The run ends with one of: `completed`, `failed`, `cancelled`, `stalled` (watchdog), `limit_reached`.

### Limits (`AgentLimits`, all enforced in code)

| Limit | Default | Environment variable |
|---|---|---|
| iterations | 8 | `NOIR_MAX_ITERATIONS` |
| tool calls per run | 40 | `NOIR_MAX_TOOL_CALLS` |
| wall-clock time | 120 s | `NOIR_MAX_RUNTIME_SECONDS` |
| per tool call | 10 s | `NOIR_TOOL_TIMEOUT_SECONDS` |
| per model call | 60 s | `NOIR_LLM_TIMEOUT_SECONDS` |
| total tokens | 200 000 | `NOIR_MAX_TOTAL_TOKENS` |
| tool result size | 6 000 chars | (code default) |
| context budget | 60 000 tokens (estimated) | (code default) |

## Tools (`core/tools.py`)

A `Tool` has a name, description, JSON schema, handler, a permission (`read` or `simulated_write`) and an optional timeout. `ToolRegistry.register` validates the schema and defaults `additionalProperties` to `false`, so unknown arguments are rejected. `execute_tool_call` never raises: it returns an error result for an unknown tool, a disallowed permission, invalid arguments, a timeout, a `ToolError` (message passed through) or any other exception (generic message; details go to the redacted log). Successful output is serialised, truncated and wrapped in `<untrusted_tool_output tool="...">`.

## Providers (`providers/`)

A provider implements `complete(system, messages, tools, max_tokens, model) -> LLMResponse`. Messages use the content-block shape documented in `core/types.py`, which is also the Anthropic wire format.

- **MockProvider:** deterministic, scripted analyst behaviour for the simulated market; can simulate delay or a hung call for tests.
- **AnthropicProvider (optional):** marks the system prompt and the tool block as cacheable (`cache_control`), maps cache read/write tokens into `Usage`, classifies errors and redacts their text. Imported lazily, so the package works without the `anthropic` library.

To add a provider, implement the protocol and register it in `providers/registry.py`.

## Context pruning (`core/pruner.py`)

Only runs when the estimate (about 4 characters per token) exceeds the budget:

1. truncate large `tool_result` payloads in older messages (the last few messages stay intact);
2. drop the oldest assistant message together with the user message that answers its tool calls, leaving a short note on the first message.

The first message (the task) is always kept, the input list is never mutated, and `validate_pairs` is used in tests to prove no `tool_use` or `tool_result` is ever orphaned.

## Watchdog and recovery (`core/watchdog.py`, `core/runner.py`)

Every event, iteration start and tool result calls `RunState.heartbeat()`. If a running run is silent for `NOIR_STALL_TIMEOUT_SECONDS`, the watchdog cancels the current attempt with reason `watchdog`; the agent returns `stalled`; the runner restarts the task up to `NOIR_MAX_RECOVERIES` times, then reports `stalled`. A hung model call is abandoned (its daemon thread keeps running but can no longer affect the run).

## Usage and cost (`core/usage.py`)

Per run: requests, input/output tokens, cache read/write tokens and an estimated cost from a configurable price table (`NOIR_PRICING_JSON`). The mock provider is priced at zero. Treat the numbers as estimates.

## Web layer (`web/app.py`)

Flask application factory around one `AgentRunner`: login with an access token, CSRF-protected JSON endpoints (`/api/run`, `/api/cancel`, `/api/state`, `/api/info`), polling UI, strict CSP. See [SECURITY.md](../SECURITY.md).

## Extension points

- **New tools:** build a `ToolRegistry` and pass it to `Agent` (see [EXAMPLE_TOOLS.md](EXAMPLE_TOOLS.md)).
- **New provider:** implement the `Provider` protocol.
- **Different permissions per run:** pass `allowed_permissions` to `Agent`.
- **Different limits:** pass an `AgentLimits`.
