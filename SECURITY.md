# Security

NoirAgent is experimental software. It has basic, tested hardening, has not had an independent security audit, and should be run locally. Do not expose it to the internet.

## Reporting a vulnerability

Please use GitHub's **private vulnerability reporting** on the repository (Security tab, "Report a vulnerability"). If that is unavailable, open an issue that describes the problem without exploit details and ask for a private channel. Do not post credentials or exploit code publicly. This is a personal project, so there is no response-time guarantee.

## What the software protects against

All of the following is enforced in code and covered by automated tests in `tests/`.

### The agent and its tools
- **Tool permissions** (`read`, `simulated_write`) are checked before a handler runs, independent of what the model or prompt says. A run is started with an explicit set of allowed permissions.
- **Argument validation.** Every tool has a strict JSON schema. Unknown properties, wrong types and out-of-range values are rejected before the handler runs.
- **Resource limits.** Maximum iterations, tool calls, wall-clock time, tokens, per-call timeouts and tool-result size. A watchdog detects stalls and cancels or restarts the run.
- **Cancellation and shutdown.** Cancellation is cooperative and also abandons blocked model or tool calls; shutdown cancels the active run.
- **Untrusted data.** Tool output is wrapped in `<untrusted_tool_output>` and cannot close the wrapper early. The system prompt tells the model not to follow instructions in tool output, but nothing depends on that: the permission and schema checks above still apply.
- **No shell, no filesystem tools.** The package contains no `shell=True`, no arbitrary command execution and no file-access tools. The demo tools only touch an in-memory simulation.
- **No real-money capability.** The package has no exchange integration or trading libraries. This is checked by a test that scans the source and dependency files, and the demo is tested to run with network access disabled.

### The web UI and API
- Binds to `127.0.0.1` by default. A non-loopback bind requires `--allow-remote` and an explicit `NOIR_TOKEN`; debug mode is refused off loopback.
- Every route except `/login` and `/healthz` requires authentication: a session cookie created by logging in with the access token (constant-time comparison), or `Authorization: Bearer <token>`.
- CSRF tokens are required on state-changing requests made with a session cookie; cookies are `HttpOnly` and `SameSite=Strict`.
- Host header allow-list (DNS-rebinding protection), request size limit, and rate limits on login failures, run starts and API calls.
- Strict Content-Security-Policy (no inline scripts or styles, no external resources), `X-Frame-Options: DENY`, `nosniff`, no-store caching.
- The browser UI writes agent output with `textContent` only; a test checks that the script never uses HTML-parsing APIs.
- Error responses are generic JSON. Details are logged after redaction.
- Secrets that look like API keys, tokens or passwords are redacted from events and logs.

## What it does not protect against

- **Not a multi-user system.** One shared access token, one run at a time, no roles.
- **Rate limiting is in memory and per process.** It resets on restart and is not shared between workers.
- **Development server.** The built-in server is Flask's development server. Use a production WSGI server and TLS for anything beyond local use, and set `NOIR_SECURE_COOKIES=true` behind HTTPS.
- **Model behaviour.** Prompt injection can still persuade a model to *ask* for things. The design limits the damage to what registered tools and their permissions allow; anyone adding powerful tools must add their own safeguards in the tool code.
- **The optional Anthropic provider** sends your prompts and tool results to the provider's API and needs an API key in the environment. It is unit-tested with a fake client only.
- **Supply chain.** Dependencies are version-ranged, not hash-pinned. CI runs `pip-audit`, which reports known vulnerabilities at the time it runs.

## Secrets handling

- No credential belongs in this repository. `.env` and related files are git-ignored; `.env.example` contains placeholders only.
- Never paste real keys into tasks: task text appears in the timeline and in logs (after redaction, which is best effort).
- If you ever commit a secret by accident, revoke it first, then clean the history.
