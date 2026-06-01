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
3. For each platform, get credentials from its web console:
   - **User ID**: shown on the personal/settings page.
   - **System Access Token**: personal settings → *Generate System Access Token*
     (this is **not** your `sk-...` relay key). API equivalent:
     `GET /api/user/self/token`.
4. Fill in `base_url`, `user_id`, `access_token` for each platform.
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
    "menu_bar": "total",            // total | platform | lowest | count | icon
    "menu_bar_platform": "",        // platform name to show when menu_bar == "platform"
    "currency_symbol": "$",
    "low_balance_threshold": 5.0,   // remaining below this (currency) shows orange
    "recent_logs": 5,               // rows per platform (0 disables)
    "show_tokens": true,
    "show_sparkline": true,         // 7-day spend sparkline
    "sparkline_days": 7
  },
  "platforms": [
    {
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

A minimal platform entry is just `base_url`, `user_id`, `access_token` (plus an
optional `name`). `quota_per_unit`, `currency_symbol` and the display name are
read from the server's public `/api/status` when omitted; explicit config always
wins. Precedence for each: **platform config → `/api/status` → global `display`
default → built-in default**.

Menu-bar modes (`display.menu_bar`):
- `total` (default) — sum of remaining balance across platforms.
- `platform` — a single platform's balance; choose it with `menu_bar_platform`
  (matched by `name`). Falls back to `total` if that platform is missing/errored.
- `lowest` — the platform closest to empty (early warning).
- `count` — number of platforms.
- `icon` — just the QuotaBar icon.

The v0.2 names (`total_balance`, `lowest_balance`, `platform_count`,
`icon_only`) are still accepted as aliases.

Config path resolution: `$QUOTABAR_CONFIG` → `$XDG_CONFIG_HOME/quotabar/config.json`
→ `~/.config/quotabar/config.json`.

Other env vars: `QUOTABAR_TIMEOUT` (HTTP timeout seconds, default `10`).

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
    "/api/user/self": {"quota": 6234567, "used_quota": 1200000,
                       "request_count": 4821, "group": "vip", "username": "alice"},
    "/api/log/self/stat": {"quota": 85000, "rpm": 12, "tpm": 3400},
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
