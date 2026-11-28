# Third-Party Notices

NoirAgent's own source code is released under the [MIT License](LICENSE) (Copyright (c) 2025 ShadowNoir). The MIT License does not cover the third-party packages below, which keep their own licenses. They are installed from PyPI and are **not vendored** in this repository.

## Runtime dependencies

Licenses as reported by each package's metadata at the time of writing (installed versions in parentheses). Re-check them when you upgrade.

| Package | Role | License |
|---|---|---|
| Flask (3.1.x) | web framework | BSD-3-Clause |
| Werkzeug (3.1.x), Jinja2 (3.1.x), MarkupSafe, ItsDangerous, Click, Blinker | Flask's dependencies | BSD-3-Clause / BSD |
| jsonschema (4.26.x), jsonschema-specifications, referencing, rpds-py, attrs | tool argument validation | MIT |
| python-dotenv (1.2.x) | optional `.env` loading | BSD-3-Clause |
| typing-extensions | typing backports (transitive) | PSF-2.0 |

## Optional dependency

| Package | Role | License |
|---|---|---|
| anthropic (2.x) | optional Anthropic provider (`pip install anthropic`) | Apache-2.0 |

## Development and CI tooling (not shipped)

| Package | Role | License |
|---|---|---|
| pytest | test runner | MIT |
| pip-audit | dependency vulnerability scan | Apache-2.0 |
| playwright-core (Node) | optional browser validation script, installed separately | Apache-2.0 |

## Assets and content

- The web UI uses **no external fonts, icons, scripts or stylesheets**. Everything is served from this repository with the system font stack.
- `noir_agent/web/static/logo.svg` and the CSS/JS were written for this project.
- The screenshots in `docs/screenshots/` are captured from the running application with fictional data.
- The simulated market uses invented asset names and generated prices; it contains no real market data.

## Provenance of the code

This repository was rebuilt from an earlier prototype. The publishable version contains new code written for NoirAgent; the earlier prototype's modules, prompts and exchange integration are not part of the current source tree. The repository history still contains that earlier code. Its origin and ownership are tracked separately by the repository owner, and the MIT license in this repository applies only to the code written for NoirAgent. Anyone relying on the license for the historical commits should confirm their provenance first.
