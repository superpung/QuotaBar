# new-api Management API Reference

The subset of the [new-api](https://github.com/QuantumNous/new-api) **management**
API used by this plugin. This is *not* the OpenAI-compatible relay API — it is
the console/admin API the web UI talks to. Official interactive docs:
<https://apifox.newapi.ai/> (focus on the management/console section).

> Endpoint paths and field names were derived from new-api `main`
> (`router/api-router.go`, `controller/*.go`, `model/*.go`). They are stable in
> practice but can change across new-api versions — treat unknown fields as
> optional.

## Base URL

Each platform has its own base URL, e.g. `https://relay.example.com`. All paths
below are appended to it.

## Authentication

The management API accepts a **System Access Token** via headers (the web UI
otherwise uses a session cookie). Send **both**:

| Header          | Value                                                       |
| --------------- | ----------------------------------------------------------- |
| `Authorization` | the System Access Token string (no `Bearer` prefix needed)  |
| `New-Api-User`  | the numeric user id that owns the token                     |

Get the token from the console: **personal settings → Generate System Access
Token**, or `GET /api/user/self/token` while authenticated. It is distinct from
`sk-...` relay keys (those call models; they cannot read the console API).

Roles: common user (1) / admin (10) / root (100). The `/self` endpoints work for
any role; `/api/channel/`, `/api/log/` (all users), `/api/user/` etc. require
admin or root.

## Response envelope

```json
{ "success": true, "message": "", "data": <payload> }
```

`success: false` carries a human message in `message`. Paginated payloads:

```json
{ "page": 1, "page_size": 10, "total": 134, "items": [ ... ] }
```

Pagination query params: `p` (1-based page) and `page_size` (≤100). Token
listing also accepts `size` as an alias for page size.

## Quota and money

Quota is stored as an **integer number of units**. To display money:

```
amount = quota / quota_per_unit          # quota_per_unit default = 500000 (1 USD)
```

`quota_per_unit` corresponds to new-api's `QuotaPerUnit`. Operators may change
it, so the plugin makes it configurable per platform.

---

## Endpoints used by the plugin

### `GET /api/status` — public server status

No authentication required. Used to auto-detect display settings so the config
can stay minimal. Relevant fields:

| Field                   | Type   | Meaning                                  |
| ----------------------- | ------ | ---------------------------------------- |
| `version`               | string | new-api server version                   |
| `quota_per_unit`        | number | units per 1 currency unit (default 500000) |
| `display_in_currency`   | bool   | whether the server shows money vs. tokens|
| `custom_currency_symbol`| string | currency symbol (e.g. `$`, `¥`)          |
| `system_name`           | string | the platform's own name (display fallback)|
| `start_time`            | number | server start time (unix seconds)         |

### `GET /api/user/self` — current user

Returns the authenticated user. Relevant fields:

| Field           | Type   | Meaning                              |
| --------------- | ------ | ------------------------------------ |
| `quota`         | int    | remaining quota (units)              |
| `used_quota`    | int    | lifetime used quota (units)          |
| `request_count` | int    | lifetime request count               |
| `group`         | string | user group (e.g. `default`, `vip`)   |
| `username`      | string | login name                           |
| `display_name`  | string | display name                         |
| `role`          | int    | 1 / 10 / 100                         |
| `status`        | int    | 1 = enabled, 2 = disabled            |

### `GET /api/log/self/stat` — usage stat over a time range

Query: `type`, `start_timestamp`, `end_timestamp` (unix seconds). Use `type=2`
(consume) for spend.

```json
{ "quota": 85000, "rpm": 12, "tpm": 3400 }
```

`quota` = units spent in the window; `rpm`/`tpm` = requests/tokens per minute.
The plugin queries this for the local calendar day to show "Today".

### `GET /api/log/self` — recent logs (paginated)

Query: `p`, `page_size`, optional `type`, `start_timestamp`, `end_timestamp`,
`token_name`, `model_name`, `group`. Each item:

| Field               | Type   | Meaning                                |
| ------------------- | ------ | -------------------------------------- |
| `created_at`        | int    | unix seconds                           |
| `type`              | int    | 1 top-up, 2 consume, 3 manage, 4 system, 5 error, 6 refund |
| `model_name`        | string | model used                             |
| `token_name`        | string | token used                             |
| `quota`             | int    | cost (units)                           |
| `prompt_tokens`     | int    | input tokens                           |
| `completion_tokens` | int    | output tokens                          |
| `use_time`          | int    | latency (seconds)                      |
| `channel_name`      | string | upstream channel                       |
| `content`           | string | free-text detail                       |

### `GET /api/token/` — API tokens (paginated)

Query: `p`, `size`. Each item:

| Field             | Type | Meaning                                |
| ----------------- | ---- | -------------------------------------- |
| `name`            | str  | token label                            |
| `status`          | int  | 1 enabled, 2 disabled, 3 expired, 4 exhausted |
| `remain_quota`    | int  | remaining quota (units)                |
| `used_quota`      | int  | used quota (units)                     |
| `unlimited_quota` | bool | if true, ignore `remain_quota`         |
| `expired_time`    | int  | unix seconds, `-1` = never             |

### `GET /api/data/self` — daily quota aggregates (sparkline)

Query: `start_timestamp`, `end_timestamp` (unix seconds). Returns an array of
per-day, per-model rows. QuotaBar fetches one window covering both the last N
days and the current month, then sums `quota` to draw the spend sparkline and
the month-to-date total. Each row:

| Field        | Type   | Meaning                              |
| ------------ | ------ | ------------------------------------ |
| `created_at` | int    | day bucket (unix seconds)            |
| `model_name` | string | model                                |
| `quota`      | int    | spend that day for that model (units)|
| `token_used` | int    | tokens that day                      |
| `count`      | int    | request count that day               |

---

## Admin-only endpoints (optional extensions)

Require `role >= 10`. Useful if you operate the platform yourself:

| Endpoint               | Purpose                                        |
| ---------------------- | ---------------------------------------------- |
| `GET /api/channel/`    | upstream channels: `status`, `balance`, `used_quota`, `response_time` |
| `GET /api/log/`        | all users' logs (same shape as `/log/self`)    |
| `GET /api/log/stat`    | platform-wide `{quota, rpm, tpm}`              |
| `GET /api/data/`       | platform-wide daily aggregates                 |
| `GET /api/user/`       | all users (paginated)                          |
| `GET /api/status`      | public server status / announcement            |

## Quick verification with curl

```bash
BASE="https://relay.example.com"
TOKEN="your-system-access-token"
UID="42"

curl -s "$BASE/api/user/self" \
  -H "Authorization: $TOKEN" -H "New-Api-User: $UID" | python3 -m json.tool
```

A `{"success": true, ...}` response confirms the credentials are correct.
