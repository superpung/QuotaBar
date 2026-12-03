# Architecture

The whole plugin is one file, `plugin/quotabar.5m.py`. This document explains how
it is organized and why.

## Execution model

SwiftBar runs the executable on a fixed schedule (encoded in the filename, e.g.
`5m`) and on demand (click → `refresh=true`). The script:

1. Parses `argv` — `--init` writes the example config and exits.
2. Loads the JSON config (or renders a setup screen if it's missing/invalid).
3. For each enabled platform, selects an adapter by `type` and collects a
   result dict. Omitted types default to `new-api`.
4. Prints a SwiftBar menu to stdout and exits 0.

SwiftBar starts a new process for each refresh. Providers may keep snapshots
of the fields they display so an intermittent failure can show cached values.

## Module map (sections within the single file)

| Section            | Responsibility                                             |
| ------------------ | ---------------------------------------------------------- |
| Constants/config   | Paths, colors, `EXAMPLE_CONFIG`, `load_config`, `--init`.  |
| HTTP client        | `request_json()` reads a provider API response.              |
| Platform adapters  | `fetch_platform()` dispatches through `PLATFORM_FETCHERS`.  |
| Formatting helpers | `fmt_money`, `fmt_int`, `fmt_age`, `sanitize`.             |
| Rendering          | `line`, `sep`, `render_*` — emit SwiftBar lines.           |
| Entry point        | `main()` — wiring + a top-level catch-all.                 |

The split between **data collection** (returns dicts, never prints) and
**rendering** (prints, never fetches) is deliberate: it makes the rendering
testable by mocking `api_get`, and keeps network concerns out of the menu logic.

## Error isolation

Three layers, outermost wins:

1. `request_data()` converts transport, HTTP, and API failures into an
   `ApiError` with a short message.
2. `fetch_platform()` catches adapter errors and marks a row as errored when
   the adapter cannot establish the account balance. Secondary calls can
   degrade their own section or display a cached snapshot.
3. `main()` wraps `render()` in a catch-all so any unexpected exception still
   produces a valid menu (`QuotaBar ⚠️`).

Net effect: one dead platform shows `⚠️` next to its name; the others render
normally; a programming bug shows an error item rather than nothing.

## new-api specifics baked in

- **Auth**: two headers (`Authorization` = System Access Token, `New-Api-User`
  = user id). See `docs/NEWAPI_API.md`.
- **Quota→money**: integer quota ÷ `quota_per_unit` (default 500000) = currency.
  Configurable per platform because operators can change `QuotaPerUnit`.
- **Pagination**: `p` + `page_size`; data is `{page,page_size,total,items}`.
- **Log types**: `2 == consume`; the plugin filters logs/stats to consume so the
  "Recent activity" and "Today" sections reflect spend, not top-ups.

## Menu structure produced

```
<menu bar: abbreviation and most recently used balance by default>
---
QuotaBar
<Platform>  <balance>            (name aligned; colored by threshold)
  Remaining / Used / Requests / Group / User
  --- Today: Spent, RPM, TPM
  --- Usage: last-N-day sparkline + total, month-to-date total
  --- Recent activity (model · cost ; tokens · age)
  --- API Tokens (name · remaining · status · expiry)
  --- Open console · new-api <version>
… repeated per platform …
---
Total balance
Today usage
Refresh · Edit config · Documentation · version
```

`line()` emits SwiftBar's exact `title | params` format — one `|` between the
title and the parameters, single spaces between parameters. (Getting this wrong
silently breaks the *second* parameter on a line, which is why earlier colored
rows appeared to lose their `font`.) With that fixed, a row can be **both**
colored and monospaced, so the balance rows are aligned and threshold-colored at
the same time. Submenu columns (model/cost, token/balance) are space-padded to a
shared width and truncate over-long names with `…`. The menu-bar abbreviation
comes from the platform's display name.

## Provider results

Adapters populate the result with a display `name`, a quota conversion `unit`,
a currency `symbol`, and an `account` containing `quota`. Adapters that return
money directly can supply `balances` as a map from currency symbols to amounts.
The renderer groups those amounts by displayed currency when totaling balances. Adapters can
also supply `used_quota`, `request_count`, and other account fields, plus
`today`, `logs`, `series`, `month_total`, `tokens`, `model_count`, and links at
the result level. The optional `last_used` Unix timestamp drives dropdown order
and the default menu-bar selection. Omit sections the provider doesn't support. A section with
an explicit `None` can display an unavailable message.

### new-api fetch order

`fetch_new_api()` calls these endpoints. The account request is required.

1. `GET /api/status` — public; supplies `quota_per_unit`, currency symbol,
   `system_name` (display-name fallback) and `version`. Auto-detection so the
   config can be minimal; explicit config overrides it.
2. `GET /api/user/self` — **fatal** if it fails (the platform row shows `⚠️`).
3. `GET /api/log/self/stat` (today) · `GET /api/data/self` (sparkline +
   month-to-date, one request) · `GET /api/log/self` (recent logs) ·
   `GET /api/token/` (API tokens) — all non-fatal.

Every request is a `GET`: the plugin is a read-only monitor and never mutates
new-api state.

### AIHubMix fetch order

1. `GET /api/user/self` supplies the account and balance using the Manage Key.
2. `GET /api/token/?num=100` supplies token rows and the most recent token
   access time. `GET /api/user/available_models` supplies a model count that the
   adapter reuses for six hours.

The adapter caches only display fields, with files scoped by API address and
credential. It shows a warning with a cached account after a transient failure.
The credential and API key values are excluded from the cache contents.
[AIHubMix CLI endpoint implementation](https://github.com/AIhubmix/platfrom-cli/blob/main/internal/api/endpoints.go)

### DeepSeek

`GET /user/balance` on the official DeepSeek API returns a JSON object with
account availability and one or more currency balances. The adapter maps these
to the shared balance and account fields. [DeepSeek balance API](https://api-docs.deepseek.com/api/get-user-balance/)

## Why Python (vs shell/Swift)

- The work is HTTP + JSON across N platforms; Python's stdlib does this with no
  dependencies, unlike shell (`jq` required) and with far less ceremony than a
  compiled Swift binary that users would have to trust/build.
- Single-file Python is the most common SwiftBar idiom and the easiest for
  contributors to read and for users to audit before pasting in their tokens.

## Extending

- **New adapter**: add a fetcher to `PLATFORM_FETCHERS`. Map its response to
  the fields the shared renderer consumes and handle optional requests within
  the adapter.
- **New per-platform metric**: collect it within the adapter and render it
  when the result includes it.
- **Admin-only views** (e.g. channel health via `GET /api/channel/`): gate on
  the role returned by `/api/user/self` and add a submenu.
- **New menu-bar mode**: extend `render_menu_bar()`.
