# Installation and configuration

## Requirements

- Python 3.10 or newer
- No exchange account, no API key and no network access are needed for the demo (mock provider).
- Optional: an Anthropic API key and the `anthropic` package to use the Anthropic provider.

## Install

```bash
git clone https://github.com/shadownoir/noir-agent.git
cd noir-agent
python -m venv .venv
```

Activate the environment (`source .venv/bin/activate` or `.venv\Scripts\activate`), then:

```bash
pip install -e .              # runtime only
pip install -e ".[dev]"       # plus pytest and pip-audit
pip install -e ".[anthropic]" # plus the optional Anthropic provider
```

Or use the launcher, which does all of this and starts the server: `python scripts/run.py`.

## Run

```bash
python -m noir_agent demo                      # one task in the terminal, mock provider
python -m noir_agent serve                     # web UI on http://127.0.0.1:5050
python -m noir_agent serve --port 5055         # another port
```

On start, `serve` prints a random access token unless you set `NOIR_TOKEN`. Sign in with it in the browser. Scripts can use `Authorization: Bearer <token>`:

```bash
curl -H "Authorization: Bearer $NOIR_TOKEN" http://127.0.0.1:5050/api/info
curl -X POST -H "Authorization: Bearer $NOIR_TOKEN" -H "Content-Type: application/json" \
     -d '{"task": "Scan the simulated market and summarise the biggest mover."}' http://127.0.0.1:5050/api/run
curl -H "Authorization: Bearer $NOIR_TOKEN" "http://127.0.0.1:5050/api/state?since=0"
```

Stop the server with Ctrl+C; an active run is cancelled during shutdown.

## Configuration

Settings come from environment variables or a local `.env` file (copy [.env.example](../.env.example); `.env` is git-ignored and real environment variables win over it).

| Variable | Default | Purpose |
|---|---|---|
| `NOIR_TOKEN` | generated per run | Access token for the UI/API. Required for non-loopback binds |
| `NOIR_HOST` / `NOIR_PORT` | `127.0.0.1` / `5050` | Bind address and port |
| `NOIR_ALLOWED_HOSTS` | (none) | Extra accepted `Host` header values, comma separated |
| `NOIR_SECURE_COOKIES` | `false` | Set `true` behind HTTPS |
| `NOIR_SECRET_KEY` | random per process | Flask session key (sessions end on restart if unset) |
| `NOIR_PROVIDER` | `mock` | `mock` or `anthropic` |
| `NOIR_MODEL` | `claude-sonnet-4-5-20250929` | Model name passed to the provider |
| `ANTHROPIC_API_KEY` | (none) | Only for `NOIR_PROVIDER=anthropic`; read from the environment only |
| `NOIR_PRICING_JSON` | built-in estimate | Price table (USD per million tokens) for the cost estimate |
| `NOIR_MAX_ITERATIONS`, `NOIR_MAX_TOOL_CALLS`, `NOIR_MAX_RUNTIME_SECONDS`, `NOIR_TOOL_TIMEOUT_SECONDS`, `NOIR_LLM_TIMEOUT_SECONDS`, `NOIR_MAX_TOTAL_TOKENS` | see [ARCHITECTURE.md](ARCHITECTURE.md) | Agent limits |
| `NOIR_STALL_TIMEOUT_SECONDS`, `NOIR_MAX_RECOVERIES` | `45`, `1` | Watchdog |

Command line flags: `serve --host --port --provider --model --debug --allow-remote`.

### Using the Anthropic provider (optional)

```bash
pip install -e ".[anthropic]"
export ANTHROPIC_API_KEY=...      # in your shell or a local .env, never in the repository
python -m noir_agent serve --provider anthropic
```

The agent will call the provider's API with your prompts and the (simulated) tool results. This provider is only unit-tested with a fake client in this repository. Check the model name and the price table for your account.

### Exposing the server beyond localhost

Not recommended. If you must: set a strong `NOIR_TOKEN`, run with `--allow-remote`, set `NOIR_ALLOWED_HOSTS` to your host name, put TLS and a production WSGI server in front, and set `NOIR_SECURE_COOKIES=true`. Read [SECURITY.md](../SECURITY.md) first.

## Tests and checks

```bash
pytest                         # 122 tests, mocked providers, fictional data
pip-audit -r requirements.txt  # known-vulnerability scan of the runtime dependencies
```

## Troubleshooting

- **"Refusing to bind"**: you passed a non-loopback `--host`. Use `127.0.0.1`, or opt in as described above.
- **"Could not start: ... ANTHROPIC_API_KEY is not set"**: the Anthropic provider needs the key in the environment; use `--provider mock` for the demo.
- **401 from the API**: send the access token (`Authorization: Bearer ...`) or sign in through the browser.
- **429**: a rate limit was hit (10 run starts per minute, 5 failed logins per five minutes). Wait and retry.
- **Lost the token**: restart the server (a new one is generated) or set `NOIR_TOKEN`.
