# Development

## Prerequisites

- macOS 11 (Big Sur) or later — SF Symbols in the menu are Big Sur+.
- [SwiftBar](https://github.com/swiftbar/SwiftBar) (`brew install swiftbar`).
- Python 3.8+ available as `python3` (Xcode Command Line Tools or Homebrew).
  The plugin uses **only the standard library** — nothing to `pip install`.

## Repository layout

```
plugin/quotabar.5m.py     The plugin (single executable file).
config.example.json      Template config; copy & fill in real values.
docs/                    Architecture, this guide, and the API reference.
```

The filename encodes the refresh interval: `new-api.<interval>.py`. `5m` means
SwiftBar re-runs the plugin every 5 minutes. Change it by renaming the file
(`new-api.1m.py`, `new-api.10m.py`, …). Avoid intervals shorter than ~1m:
new-api has server-side rate limiting and each refresh makes several requests
per platform.

## First-time setup

1. Install SwiftBar and pick a plugin folder on first launch.
2. Generate config:
   ```bash
   python3 plugin/quotabar.5m.py --init
   # writes ~/.config/quotabar/config.json (mode 0600)
   ```
3. For each new-api platform, get credentials from its web console:
   - **User ID**: shown on the personal/settings page.
   - **System Access Token**: personal settings → *Generate System Access Token*
     (this is **not** your `sk-...` relay key). API equivalent:
     `GET /api/user/self/token`.
4. Fill in `base_url`, `user_id`, and `access_token` for each new-api platform.
   For custom platforms, use the configuration for the corresponding adapter.
5. Symlink (or copy) the plugin into your SwiftBar plugin folder:
   ```bash
   ln -s "$(pwd)/plugin/quotabar.5m.py" "$HOME/path/to/SwiftBar/Plugins/quotabar.5m.py"
   chmod +x plugin/quotabar.5m.py
   ```
6. SwiftBar → *Refresh All*.

## Configuration reference

```jsonc
{
  "display": {
    "menu_bar": "recent",           // recent | total | platform | lowest | count | icon
    "menu_bar_platform": "",        // platform name to show when menu_bar == "platform"
    "currency_symbol": "$",
    "low_balance_threshold": 5.0,   // remaining below this (currency) shows orange
    "recent_logs": 5,               // rows per platform (0 hides the rows)
    "show_tokens": true,
    "show_sparkline": true,         // 7-day spend sparkline
    "sparkline_days": 7
  },
  "platforms": [
    {
      "type": "new-api",                 // optional; default for existing configs
      "name": "My Relay",                 // optional; falls back to server system_name
      "base_url": "https://relay.example.com",
      "user_id": 42,
      "access_token": "xxxxxxxx",          // System Access Token
      "enabled": true,                     // set false to skip
      "quota_per_unit": 500000,            // optional; auto-detected from /api/status
      "currency_symbol": "$"               // optional; auto-detected from /api/status
    }
  ]
}
```

A minimal new-api entry has `base_url`, `user_id`, and `access_token`.
Omitted platform settings use values from the public `/api/status` where available.
Precedence is platform config → `/api/status` → global display settings → built-in defaults.

Menu-bar modes (`display.menu_bar`):
- `recent` (default) — abbreviation and balance of the most recently used platform.
- `total` — sum of remaining balances, grouped by displayed currency.
- `platform` — a single platform's balance; choose it with `menu_bar_platform`
  (matched by `name`). Falls back to `total` if that platform is missing/errored.
- `lowest` — the platform with the lowest balance in the display currency, or
  the first available currency if the display currency is absent.
- `count` — number of platforms.
- `icon` — just the QuotaBar label.

The dropdown always lists platforms by latest usage. Platforms with the same
timestamp or with unknown activity keep their relative configuration order.
new-api uses the latest consumption record and falls back to token access times.
AIHubMix uses token access times. Hiding log or token rows still allows the
adapter to read timestamps for sorting.

The v0.2 names (`total_balance`, `lowest_balance`, `platform_count`,
`icon_only`) are still accepted as aliases.

Config path resolution: `$QUOTABAR_CONFIG` → `$XDG_CONFIG_HOME/quotabar/config.json`
→ `~/.config/quotabar/config.json`.

Other env vars: `QUOTABAR_TIMEOUT` (HTTP timeout seconds, default `10`).

### AIHubMix

```json
{"type": "aihubmix", "name": "AIHubMix"}
```

QuotaBar uses the Manage Key in `AIHUBMIX_TOKEN` and falls back to the saved
login in `~/.aihubmix/config.json`. The official CLI is one way to set up that
login with `aihubmix login`. QuotaBar sends the read-only requests directly with
Python's standard library. [AIHubMix CLI documentation](https://docs.aihubmix.com/cn/api/aihubmix-cli)

Optional fields for this adapter

- `proxy_url` sets an HTTP proxy for this platform. Use `http://127.0.0.1:7890`
  to match the standalone AIHubMix plugin's proxy.
- `token_env` selects an environment variable holding this account's Manage Key.
  QuotaBar reports a configuration error if the named variable is empty.
- `credentials_file` points to a CLI-format JSON file for a different account.
  Given both fields, `token_env` supplies the key.
- `base_url` overrides the AIHubMix API address. The default is the HTTPS address
  in the credential file or `https://aihubmix.com`.

The adapter displays USD balances, cumulative usage, request counts, API tokens,
and available model counts. The shared `show_tokens` setting controls token row
visibility. Failed account queries can display the last successful snapshot with a
cache warning. The model count is reused for six hours. Authentication and
permission failures for a query disable its cache fallback.

### DeepSeek

```json
{"type": "deepseek", "name": "DeepSeek"}
```

Set `DEEPSEEK_API_KEY` in SwiftBar's environment or add `api_key` to this entry
in your local config. The per-platform `api_key` takes precedence.

DeepSeek reports USD or CNY balances. QuotaBar shows the available balance,
remaining grants, and topped-up funds in their reported currencies. The
balance endpoint supplies no usage timestamps or daily totals, so the entry
sorts with platforms whose activity is unknown. Use `display.menu_bar` set to
`platform` with `menu_bar_platform` set to `DeepSeek` to pin its balance.
[DeepSeek balance API](https://api-docs.deepseek.com/api/get-user-balance/)

## Running and debugging

```bash
# Compile-check
python3 -m py_compile plugin/quotabar.5m.py

# Render the menu to stdout exactly as SwiftBar will
python3 plugin/quotabar.5m.py

# Point at a scratch config
QUOTABAR_CONFIG=/tmp/test.json python3 plugin/quotabar.5m.py
```

SwiftBar shows `⚠️` in the menu bar when a plugin exits non-zero or errors; open
*Console.app* and filter for SwiftBar to see stderr. You can also enable
`defaults write com.ameba.Swiftbar PluginDebugMode -bool YES`.

## Testing rendering without a live server

The render functions are pure-ish (they print). Mock `api_get` to exercise them:

```python
import importlib.util
spec = importlib.util.spec_from_file_location("plug", "plugin/quotabar.5m.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

m.api_get = lambda platform, route, params=None: {
    "/api/status": {},
    "/api/user/self": {"quota": 6234567, "used_quota": 1200000,
                       "request_count": 4821, "group": "vip", "username": "alice"},
    "/api/log/self/stat": {"quota": 85000, "rpm": 12, "tpm": 3400},
    "/api/data/self": [],
    "/api/log/self": {"items": []},
    "/api/token/": {"items": []},
}[route]

m.render({"display": {}, "platforms":
         [{"name": "Relay A", "base_url": "https://a.example.com",
           "user_id": 1, "access_token": "tok"}]})
```

## Releasing

1. Update `PLUGIN_VERSION` and the `<xbar.version>` metadata header (keep equal).
2. Add a `CHANGELOG.md` entry.
3. Tag `vX.Y.Z` and create a GitHub release.
4. (Optional) Submit to the SwiftBar Plugin Repository.

## Coding conventions

- Standard library only; 4-space indentation; `snake_case`.
- Data-fetching functions return values; rendering functions print via
  `line()` / `sep()`. Don't mix the two.
- Wrap every per-platform network section so one failure can't blank the menu.
- Keep user-facing strings English and route all money formatting through
  `fmt_money()`.
