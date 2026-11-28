# NoirAgent

**An experimental LLM agent orchestration framework.**

NoirAgent is a small, readable implementation of the pieces every tool-using LLM agent needs: an execution loop, JSON-schema tool definitions, safe tool dispatch with batching, a provider abstraction, context pruning, a watchdog with recovery, prompt caching, token and cost tracking, and a web UI. The bundled demo runs on a **simulated market with fictional assets**, so it works without any API key, account or network connection.

> **Experimental software.** NoirAgent is a portfolio and learning project. It is not an AGI, not a trading product, and has not been validated for production use. It never places real orders and contains no exchange integration. Nothing in it is financial advice.

![NoirAgent after a completed run: status, token usage and the step-by-step timeline](docs/screenshots/run-complete.png)

## What it demonstrates

| Area | What is implemented |
|---|---|
| Agent loop | Iterate "ask the model, run requested tools, feed back results" until the model finishes or a limit is hit |
| Tools | Registry with strict JSON schemas, per-tool permissions, argument validation, timeouts, result size caps |
| Batching | Several tool calls from one model turn run in parallel, results are returned in call order |
| Providers | `Provider` interface with a deterministic **mock** provider and an optional **Anthropic** provider |
| Context | Pruning that truncates old tool results, then drops whole exchanges while keeping `tool_use` / `tool_result` pairs valid |
| Reliability | Watchdog that detects a stalled run and restarts the task, plus cancellation and clean shutdown |
| Cost | Token usage, prompt-cache read/write counts and an estimated cost per run |
| Safety | Limits and permissions enforced in code, untrusted tool output, authenticated web UI (see [Security model](#security-model)) |

## Quick start

Requires Python 3.10 or newer.

```bash
git clone https://github.com/shadownoir/noir-agent.git
cd noir-agent
python -m venv .venv
.venv/bin/pip install -e .          # Windows: .venv\Scripts\pip install -e .

# terminal demo (no network, no API key)
.venv/bin/python -m noir_agent demo

# web UI on http://127.0.0.1:5050
.venv/bin/python -m noir_agent serve
```

`serve` prints a random **access token** at startup. Open the URL, sign in with that token, pick an example task and press **Run**. Set `NOIR_TOKEN` to choose your own token. `python scripts/run.py` does the virtual environment, install and start in one step.

More detail: [docs/INSTALLATION.md](docs/INSTALLATION.md).

## Architecture

```mermaid
flowchart LR
    UI[Web UI / CLI] -->|task| Runner
    subgraph Core
        Runner --> Agent
        Watchdog -. cancel on stall .-> Runner
        Agent --> Pruner[Context pruner]
        Agent --> Registry[Tool registry<br/>schema + permission + timeout]
        Agent --> Usage[Usage & cost tracker]
    end
    Agent -->|messages, tool schemas| Provider
    Provider --> Mock[Mock provider]
    Provider --> Anthropic[Anthropic provider<br/>optional, prompt caching]
    Registry --> Demo[Demo tools]
    Demo --> Market[(Simulated market<br/>paper portfolio)]
    Runner --> State[(Run state & events)]
    State --> UI
```

The generic core (`noir_agent/core`) has no domain knowledge. The demo (`noir_agent/demo`) is the only place that knows about markets, and it is a simulation. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the loop, limits and extension points, and [docs/EXAMPLE_TOOLS.md](docs/EXAMPLE_TOOLS.md) for how to define a tool.

## Security model

Restrictions are enforced in code, never only through the system prompt:

- **Local by default.** The server binds to `127.0.0.1`. Binding elsewhere needs `--allow-remote` and an explicit `NOIR_TOKEN`. Flask debug mode is off and refused on non-loopback addresses.
- **Authentication on every control endpoint.** Session cookie after login (or `Authorization: Bearer`), CSRF tokens on state-changing routes, `SameSite=Strict`, Host header allow-list.
- **No XSS.** Agent output is untrusted and rendered with `textContent` only; strict Content-Security-Policy without inline script or style.
- **Tools cannot exceed their permissions.** Unknown tools, unknown arguments, schema violations and disallowed permissions are rejected before any handler runs. The simulator enforces its own order limits (no leverage, no shorting).
- **Bounded runs.** Iteration, tool-call, runtime, token, per-call timeout and result-size limits; cancellation and watchdog recovery.
- **Untrusted tool output.** Results are wrapped as data and cannot close their own wrapper.
- **Quiet failures.** Clients get generic errors; secrets are redacted from events and logs.

Full details and the threat model: [SECURITY.md](SECURITY.md).

## Tests

```bash
pip install -e ".[dev]"
pytest
```

The suite (122 tests) uses mocked providers and fictional data only: tools and permissions, pruning, the agent loop and its limits, cancellation, watchdog recovery, the simulated market, authentication, CSRF, XSS, request limits, redaction, and checks that the package has no exchange code and runs with network access disabled. GitHub Actions runs the tests and a dependency audit on every push.

`scripts/validation_ui.mjs` drives the web UI in a real browser (login, XSS probe, run, cancel, mobile layout). It needs `playwright-core` and a local Chrome and is not part of CI.

## Known limitations

- It is a demonstration: one run at a time, one in-memory paper portfolio, no persistence, no multi-user support.
- The Anthropic provider is unit-tested against a fake client only. It has not been exercised against the live API in this repository's validation.
- Cost figures are estimates from a configurable price table, not billing data.
- Rate limiting is in memory and per process. The built-in server is Flask's development server; put a production WSGI server and TLS in front of anything beyond local use.
- Context pruning uses a character-based token estimate, not a real tokenizer.
- The mock provider follows a fixed script; it shows the orchestration, not model intelligence.

## History note

Earlier versions of this project (see the Git history) experimented with an LLM agent connected to a crypto exchange. That integration, its trading prompts and its credentials-handling code were removed. The publishable version contains only the simulated demo, and the repository history was sanitised before publication.

## Project layout

```
noir_agent/
  core/        agent loop, tools, pruner, usage, watchdog, runner, state
  providers/   base interface, mock, optional Anthropic
  demo/        simulated market, demo tools, demo prompt
  web/         Flask app, templates, static assets
tests/         pytest suite
docs/          architecture, installation, example tools, screenshots
scripts/       run.py launcher, browser validation script
```

## License

MIT. See [LICENSE](LICENSE). Third-party components and their licenses are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Developed by [ShadowNoir](https://github.com/shadownoir).
