# AGENTS.md

Guidance for AI coding agents (and humans) working in this repository.

## What this project is

**QuotaBar** is a **single-file
[SwiftBar](https://github.com/swiftbar/SwiftBar) plugin** that shows the
balance, usage, recent logs and API tokens of one or more
[new-api](https://github.com/QuantumNous/new-api) platforms in the macOS menu
bar. The plugin file is `plugin/quotabar.5m.py` (the `.5m` is SwiftBar's refresh
interval). new-api is a self-hostable LLM API gateway/relay; many users
run accounts on several different new-api deployments at once, so the plugin is
**multi-platform by design**.

It is conceptually similar to [CodexBar](https://github.com/steipete/CodexBar)
(which monitors first-party Codex/Claude usage) but targets new-api relays
instead, which CodexBar does not support.

## Golden rules

1. **Keep the plugin a single, dependency-free file.** `plugin/quotabar.5m.py`
   uses only the Python 3 standard library (`urllib`, `json`, …). Do **not** add
   third-party packages or split it into local imports — SwiftBar installs a
   plugin by copying one executable file into its plugin folder, and local
   imports would break that. If you genuinely need shared code, vendor it inline.
2. **Never commit secrets.** Real config (with access tokens) lives outside the
   repo at `~/.config/quotabar/config.json`. Only `config.example.json`
   and the in-code `EXAMPLE_CONFIG` (placeholders only) belong in git. See
   `.gitignore`.
3. **The menu bar must never go blank.** Every failure path renders a readable
   item. A single platform being down must not hide the others — per-platform
   calls are isolated and errors are shown inline (`⚠️`).
4. **Stay faithful to the SwiftBar output format.** Header before the first
   `---`; body after; `--` prefixes nest submenus. A single ` | ` separates a
   line's title from its `key=value` params, which are then space-separated (not
   ` | `-separated) — getting this wrong silently breaks every param after the
   first. Use the `line()` / `sep()` helpers rather than hand-printing.

## Layout

```
plugin/quotabar.5m.py     The plugin. The ".5m" is the SwiftBar refresh interval.
install.sh               One-click installer; attached to every release.
.github/workflows/       CI: attaches install.sh + the plugin to each release.
config.example.json      Copy to ~/.config/quotabar/config.json and edit.
docs/ARCHITECTURE.md     How the plugin is structured internally.
docs/DEVELOPMENT.md      Setup, install, test, release.
docs/NEWAPI_API.md       The new-api management endpoints this plugin relies on.
README.md                User-facing intro & install.
```

## new-api management API (what the plugin calls)

Authentication uses the **management** API (not the `sk-` relay key). Every
request sends two headers:

| Header          | Value                                                   |
| --------------- | ------------------------------------------------------- |
| `Authorization` | the **System Access Token** (`GET /api/user/self/token`)|
| `New-Api-User`  | the numeric user id                                     |

Endpoints used (all return `{success, message, data}`):

| Endpoint                     | Role   | Purpose                              |
| ---------------------------- | ------ | ------------------------------------ |
| `GET /api/status`            | public | version, quota_per_unit, currency, system_name (auto-detect) |
| `GET /api/user/self`         | user   | quota, used_quota, request_count, group |
| `GET /api/log/self/stat`     | user   | `{quota, rpm, tpm}` for a time range |
| `GET /api/log/self`          | user   | recent logs (paginated)              |
| `GET /api/data/self`         | user   | daily quota aggregates (sparkline)   |
| `GET /api/token/`            | user   | API tokens (+ `expired_time`)        |
| `GET /api/channel/`          | admin  | channel health/balance (not yet used)|

Quota is an integer; **USD = quota / `quota_per_unit`** (default `500000`).
Pagination params: `p` (1-based) and `page_size`; response is
`{page, page_size, total, items}`. Full reference: `docs/NEWAPI_API.md`.

## How to run / test

No build step. The plugin is a script.

```bash
# Lint/compile
python3 -m py_compile plugin/quotabar.5m.py

# Run it the way SwiftBar does (prints the menu to stdout)
python3 plugin/quotabar.5m.py

# Use a throwaway config without touching your real one
QUOTABAR_CONFIG=/tmp/test.json python3 plugin/quotabar.5m.py --init
QUOTABAR_CONFIG=/tmp/test.json python3 plugin/quotabar.5m.py
```

When changing rendering, prefer mocking `api_get` (see the example in
`docs/DEVELOPMENT.md`) so tests don't hit a live server.

## Conventions

- Python: standard library only, 4-space indent, `snake_case`, keep functions
  small and pure where possible. Rendering functions print; data functions return.
- Match the existing comment density — explain *why*, not *what*.
- User-visible strings are English. Quotas are shown in the configured currency.
- Bump `PLUGIN_VERSION` in the plugin and the `<xbar.version>` metadata together,
  and add a `CHANGELOG.md` entry, when releasing.

## Out of scope (don't add without discussion)

- Writing/mutating new-api state (top-ups, deleting tokens, editing channels).
  This is a **read-only monitor**.
- Bundling a packaged `.app` or background daemon — SwiftBar is the host.
- Telemetry/analytics or any outbound network call other than to the user's own
  configured new-api platforms.
