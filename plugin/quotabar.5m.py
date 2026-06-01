#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# <xbar.title>QuotaBar</xbar.title>
# <xbar.version>v0.5.0</xbar.version>
# <xbar.author>Super Lee</xbar.author>
# <xbar.author.github>superpung</xbar.author.github>
# <xbar.desc>Monitor quota, usage and logs across multiple new-api platforms in the macOS menu bar.</xbar.desc>
# <xbar.dependencies>python3</xbar.dependencies>
# <xbar.abouturl>https://github.com/superpung/QuotaBar</xbar.abouturl>
#
# <swiftbar.hideRunInTerminal>true</swiftbar.hideRunInTerminal>
# <swiftbar.hideLastUpdated>false</swiftbar.hideLastUpdated>
# <swiftbar.hideAbout>true</swiftbar.hideAbout>
# <swiftbar.hideDisablePlugin>true</swiftbar.hideDisablePlugin>
# <swiftbar.hideSwiftBar>true</swiftbar.hideSwiftBar>
# <swiftbar.environment>[QUOTABAR_CONFIG=]</swiftbar.environment>
"""QuotaBar — a single-file SwiftBar plugin for new-api.

Shows the balance, usage, recent logs and API tokens of one or more new-api
(https://github.com/QuantumNous/new-api) platforms in the macOS menu bar.

Each platform authenticates against the new-api *management* API with two
headers: ``Authorization`` (a System Access Token) and ``New-Api-User`` (the
numeric user id). The file is intentionally self-contained (standard library
only, no local imports) so installing is "copy one file" into SwiftBar's
plugin folder.
"""

import json
import os
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta

# --------------------------------------------------------------------------- #
# Constants & configuration                                                   #
# --------------------------------------------------------------------------- #

PLUGIN_VERSION = "0.5.0"
REPO_URL = "https://github.com/superpung/QuotaBar"

# new-api stores quota as integer "units"; this is the default amount of units
# that equals 1 USD (QuotaPerUnit in new-api: 500000). It is auto-detected per
# platform from /api/status and can be overridden in the config.
DEFAULT_QUOTA_PER_UNIT = 500000.0

HTTP_TIMEOUT = float(os.environ.get("QUOTABAR_TIMEOUT", "10"))

# Colors (light,dark) tuned for both menu bar appearances.
COLOR_OK = "#1a7f37,#3fb950"
COLOR_WARN = "#9a6700,#d29922"
COLOR_BAD = "#cf222e,#f85149"
COLOR_MUTED = "#57606a,#8b949e"

# Monospaced font for the dropdown's number rows so digits line up. (The menu
# bar itself keeps the default system font.)
MONO = "Menlo"

# Point sizes for dropdown rows. Every primary data row shares SIZE_BODY so the
# columns look even; secondary detail rows (token counts, expiry) are one step
# smaller.
SIZE_BODY = 13
SIZE_DETAIL = 12

# Sparkline ramp, low -> high.
SPARK_BLOCKS = "▁▂▃▄▅▆▇█"

# Narrow menu-bar icon (the balance text sits next to it, so keep it slim).
MENUBAR_ICON = "bolt.fill"

# Max display width (in monospaced cells) for each aligned name column. Names
# longer than the cap are truncated with an ellipsis; shorter ones are padded.
NAME_CAP_PLATFORM = 24
NAME_CAP_MODEL = 28
NAME_CAP_TOKEN = 24


def config_path():
    """Resolve the config file path (env override -> XDG-ish default)."""
    env = os.environ.get("QUOTABAR_CONFIG", "").strip()
    if env:
        return os.path.expanduser(env)
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "quotabar", "config.json")


# Minimal example: quota_per_unit / currency_symbol are auto-detected from each
# platform's /api/status, so they are not written here.
EXAMPLE_CONFIG = {
    "display": {
        "menu_bar": "total",  # total | platform | lowest | count | icon
        "menu_bar_platform": "",  # platform name to show when menu_bar == "platform"
        "currency_symbol": "$",
        "low_balance_threshold": 5.0,  # warn (orange) below this currency value
        "recent_logs": 5,  # recent log rows per platform (0 disables)
        "show_tokens": True,
        "show_sparkline": True,  # 7-day spend sparkline per platform
        "sparkline_days": 7,
    },
    "platforms": [
        {
            "name": "Example Relay",
            "base_url": "https://your-newapi-domain.com",
            "user_id": 1,
            "access_token": "PUT-YOUR-SYSTEM-ACCESS-TOKEN-HERE",
            "enabled": True,
        }
    ],
}


def load_config():
    """Load config; return (config_dict_or_None, error_string_or_None)."""
    path = config_path()
    if not os.path.exists(path):
        return None, "missing"
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle), None
    except json.JSONDecodeError as exc:
        return None, f"Invalid JSON in config: {exc}"
    except OSError as exc:
        return None, f"Cannot read config: {exc}"


def write_example_config():
    """Create the example config if absent; return the path."""
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(EXAMPLE_CONFIG, handle, indent=2)
        os.chmod(path, 0o600)  # tokens are secrets
    return path


# --------------------------------------------------------------------------- #
# new-api HTTP client                                                         #
# --------------------------------------------------------------------------- #


class ApiError(Exception):
    """A failed management-API request (transport, HTTP, or business error)."""


def api_get(platform, route, params=None):
    """GET a management endpoint and return the decoded ``data`` field.

    Raises ApiError on transport/HTTP/business errors.
    """
    url = platform["base_url"].rstrip("/") + route
    if params:
        url += "?" + urllib.parse.urlencode(params)

    req = urllib.request.Request(url, method="GET")
    req.add_header("Authorization", str(platform["access_token"]))
    req.add_header("New-Api-User", str(platform["user_id"]))
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", f"QuotaBar/{PLUGIN_VERSION}")

    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise ApiError(f"HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise ApiError(f"{getattr(exc, 'reason', exc)}") from exc
    except (TimeoutError, OSError) as exc:
        raise ApiError(f"{exc}") from exc

    try:
        body = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ApiError("non-JSON response") from exc

    if not body.get("success", False):
        raise ApiError(body.get("message") or "request failed")
    return body.get("data")


def try_get(platform, route, params=None):
    """Like api_get, but return None instead of raising (for non-fatal calls)."""
    try:
        return api_get(platform, route, params)
    except ApiError:
        return None


def day_bounds(days_back=0):
    """Return (start_ts, end_ts) in seconds for a local calendar window.

    days_back=0 is today; days_back=6 starts six days ago through now (used for
    the sparkline window).
    """
    now = datetime.now()
    midnight = datetime(now.year, now.month, now.day)
    start = midnight - timedelta(days=days_back)
    end = midnight + timedelta(days=1)
    return int(start.timestamp()), int(end.timestamp())


def resolve_unit_symbol_name(platform, status, display):
    """Pick quota_per_unit, currency symbol and display name.

    Precedence: explicit platform config > /api/status detection > global
    display default > built-in default.
    """
    status = status or {}

    unit = platform.get("quota_per_unit") or status.get("quota_per_unit")
    unit = float(unit or DEFAULT_QUOTA_PER_UNIT) or DEFAULT_QUOTA_PER_UNIT

    status_symbol = None
    if status.get("display_in_currency", True):
        status_symbol = (status.get("custom_currency_symbol") or "").strip() or None
    symbol = platform.get("currency_symbol") or status_symbol or display.get("currency_symbol") or "$"

    name = platform.get("name") or status.get("system_name") or platform.get("base_url", "")
    return unit, symbol, name


def month_spend(rows):
    """Sum quota for rows whose day falls in the current calendar month."""
    month_start = date.today().replace(day=1)
    total = 0
    for row in rows or []:
        try:
            day = datetime.fromtimestamp(int(row.get("created_at", 0))).date()
        except (TypeError, ValueError, OSError, OverflowError):
            continue
        if day >= month_start:
            total += int(row.get("quota", 0) or 0)
    return total


def fetch_usage(platform, display):
    """Fetch /api/data/self once; return {'series', 'month_total'} or None.

    The window covers both the sparkline (last N days) and the current month so
    a single request feeds both.
    """
    days = int(display.get("sparkline_days", 7) or 7)
    today = date.today()
    span = max(days, (today - today.replace(day=1)).days + 1)
    start, end = day_bounds(span - 1)
    rows = try_get(platform, "/api/data/self", {"start_timestamp": start, "end_timestamp": end})
    if rows is None:
        return None
    series = daily_spend_series(rows, days) if display.get("show_sparkline", True) and days > 0 else None
    return {"series": series, "month_total": month_spend(rows)}


def fetch_items(platform, route, params, enabled=True):
    """Fetch a paginated endpoint's items: [] if disabled, None if the call fails."""
    if not enabled:
        return []
    page = try_get(platform, route, params)
    return None if page is None else (page.get("items") or [])


def fetch_platform(platform, display):
    """Collect everything we want to show for a single platform.

    Only the /api/user/self call is fatal — every other section degrades to
    "unavailable" so one slow endpoint can't blank a row.
    """
    result = {
        "name": platform.get("name", platform.get("base_url", "platform")),
        "base_url": platform.get("base_url", "").rstrip("/"),
        "ok": False,
        "error": None,
    }

    for field in ("base_url", "user_id", "access_token"):
        if not platform.get(field):
            result["error"] = f"config missing '{field}'"
            return result

    # Public status (version + currency settings); auto-detects display values.
    result["status"] = try_get(platform, "/api/status")
    result["unit"], result["symbol"], result["name"] = resolve_unit_symbol_name(platform, result["status"], display)

    # Current user is the only fatal call.
    try:
        result["self"] = api_get(platform, "/api/user/self")
    except ApiError as exc:
        result["error"] = str(exc)
        return result

    start_ts, end_ts = day_bounds(0)
    result["today"] = try_get(
        platform, "/api/log/self/stat", {"type": 2, "start_timestamp": start_ts, "end_timestamp": end_ts}
    )
    usage = fetch_usage(platform, display)
    result["series"] = usage["series"] if usage else None
    result["month_total"] = usage["month_total"] if usage else None
    result["logs"] = fetch_items(
        platform,
        "/api/log/self",
        {"p": 1, "page_size": int(display.get("recent_logs", 5)), "type": 2},
        enabled=int(display.get("recent_logs", 5)) > 0,
    )
    result["tokens"] = fetch_items(
        platform, "/api/token/", {"p": 1, "size": 100}, enabled=display.get("show_tokens", True)
    )
    result["ok"] = True
    return result


def daily_spend_series(rows, days):
    """Sum /api/data/self rows into a per-day quota list, oldest -> newest."""
    today = date.today()
    buckets = defaultdict(int)
    for row in rows or []:
        try:
            day = datetime.fromtimestamp(int(row.get("created_at", 0))).date()
        except (TypeError, ValueError, OSError, OverflowError):
            continue
        buckets[day] += int(row.get("quota", 0) or 0)
    return [buckets[today - timedelta(days=offset)] for offset in range(days - 1, -1, -1)]


# --------------------------------------------------------------------------- #
# Formatting helpers                                                          #
# --------------------------------------------------------------------------- #


def fmt_money(quota, unit, symbol="$"):
    """Format an integer quota as a currency string (e.g. ``$12.47``)."""
    if quota is None:
        return "—"
    value = quota / unit
    if abs(value) >= 1000:
        return f"{symbol}{value:,.0f}"
    if abs(value) >= 1:
        return f"{symbol}{value:.2f}"
    # Sub-unit costs: up to 4 decimals, trailing zeros stripped, min 2 kept.
    intpart, _, frac = f"{value:.4f}".rstrip("0").partition(".")
    if len(frac) < 2:
        frac = (frac + "00")[:2]
    return f"{symbol}{intpart}.{frac}"


def fmt_int(value):
    """Format an integer with thousands separators."""
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "0"


def fmt_age(timestamp):
    """Human 'time ago' for a unix-seconds timestamp."""
    try:
        delta = time.time() - int(timestamp)
    except (TypeError, ValueError):
        return ""
    delta = max(delta, 0)
    if delta < 60:
        return f"{int(delta)}s ago"
    if delta < 3600:
        return f"{int(delta / 60)}m ago"
    if delta < 86400:
        return f"{int(delta / 3600)}h ago"
    return f"{int(delta / 86400)}d ago"


def fmt_until(timestamp):
    """Human countdown to a future unix-seconds timestamp, else ''."""
    try:
        delta = int(timestamp) - time.time()
    except (TypeError, ValueError):
        return ""
    if delta <= 0:
        return "expired"
    if delta < 3600:
        return f"in {int(delta / 60)}m"
    if delta < 86400:
        return f"in {int(delta / 3600)}h"
    return f"in {int(delta / 86400)}d"


def sparkline(values):
    """Render a list of numbers as a unicode block sparkline."""
    if not values:
        return ""
    peak = max(values)
    if peak <= 0:
        return SPARK_BLOCKS[0] * len(values)
    last = len(SPARK_BLOCKS) - 1
    return "".join(SPARK_BLOCKS[min(last, int(val / peak * last + 0.5))] for val in values)


def sanitize(text):
    """Make a string safe for a single SwiftBar menu line."""
    if text is None:
        return ""
    return str(text).replace("\n", " ").replace("\r", " ").replace("|", "¦").strip()


def char_cells(char):
    """Display width of one character: 2 for CJK/full-width, else 1."""
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def disp_width(text):
    """Monospaced display width of a string, counting CJK characters as 2."""
    return sum(char_cells(char) for char in text)


def truncate_disp(text, max_cells):
    """Truncate to at most ``max_cells`` cells, appending '…' when shortened."""
    if disp_width(text) <= max_cells:
        return text
    out = []
    used = 0
    for char in text:
        width = char_cells(char)
        if used + width > max_cells - 1:  # leave one cell for the ellipsis
            break
        out.append(char)
        used += width
    return "".join(out) + "…"


def col(name, width):
    """Truncate ``name`` to ``width`` cells, then right-pad with spaces.

    With the monospaced font this makes the following text start at the same
    column for every row in a group.
    """
    name = truncate_disp(name, width)
    return name + " " * max(0, width - disp_width(name))


def align_width(names, cap):
    """Target column width for a group of names: the longest, capped at ``cap``."""
    widths = [disp_width(name) for name in names if name]
    return min(max(widths), cap) if widths else 0


def line(title="", level=0, **params):
    """Emit one SwiftBar menu line.

    ``level`` controls submenu nesting via the ``--`` prefix. ``params`` become
    ``key=value`` modifiers (color, href, sfimage, bash, refresh, font, ...).
    SwiftBar separates the title from the parameters with a single ``|`` and the
    parameters from each other with spaces; values containing spaces are quoted.
    """
    prefix = "--" * level
    text = (prefix + " " if prefix else "") + sanitize(title)
    parts = []
    for key, value in params.items():
        if value is None:
            continue  # None means "omit this parameter"
        if value is True:
            value = "true"
        elif value is False:
            value = "false"
        sval = str(value)
        if (" " in sval or "\t" in sval) and not (sval.startswith('"') and sval.endswith('"')):
            inner = sval.replace('"', "'")
            sval = f'"{inner}"'
        parts.append(f"{key}={sval}")
    print(f"{text} | {' '.join(parts)}" if parts else text)


def sep(level=0):
    """Emit a SwiftBar separator at the given submenu level."""
    print(("--" * level + "---") if level else "---")


# --------------------------------------------------------------------------- #
# Rendering                                                                   #
# --------------------------------------------------------------------------- #

LOG_TYPE_NAMES = {1: "Top-up", 2: "Consume", 3: "Manage", 4: "System", 5: "Error", 6: "Refund"}


def money_of(result, quota):
    """Format ``quota`` using a platform result's unit and currency symbol."""
    return fmt_money(quota, result.get("unit", DEFAULT_QUOTA_PER_UNIT), result.get("symbol", "$"))


def balance_color(remaining_usd, threshold):
    """Pick the color for a balance based on the low-balance threshold."""
    if remaining_usd <= 0:
        return COLOR_BAD
    return COLOR_OK if remaining_usd >= threshold else COLOR_WARN


def platform_balance(result):
    """Remaining balance of one result in its configured currency."""
    return result["self"].get("quota", 0) / result.get("unit", DEFAULT_QUOTA_PER_UNIT)


def render_no_config(error):
    """Render the setup screen shown when no (valid) config exists."""
    line("QuotaBar", sfimage=MENUBAR_ICON)
    sep()
    path = config_path()
    plugin = os.environ.get("SWIFTBAR_PLUGIN_PATH", "")
    if error == "missing":
        line("No config found", color=COLOR_WARN)
        line(f"Expected at: {path}", color=COLOR_MUTED)
        sep()
        if plugin:
            line("Create example config", bash=plugin, param0="--init", terminal=False, refresh=True)
    else:
        line("Config error", color=COLOR_BAD)
        line(sanitize(error), color=COLOR_MUTED)
    line("Open config folder", bash="/usr/bin/open", param1=os.path.dirname(path), terminal=False)
    sep()
    line("Documentation", href=REPO_URL)
    line("Refresh", refresh=True)


def render_account(result):
    """Render the remaining/used/requests/group/user block."""
    user = result["self"] or {}
    line(f"Remaining: {money_of(result, user.get('quota', 0))}", level=1, font=MONO, size=SIZE_BODY)
    line(f"Used: {money_of(result, user.get('used_quota', 0))}", level=1, font=MONO, size=SIZE_BODY)
    line(f"Requests: {fmt_int(user.get('request_count', 0))}", level=1, font=MONO, size=SIZE_BODY)
    group = user.get("group", "")
    if group:
        line(f"Group: {group}", level=1, font=MONO, size=SIZE_BODY)
    label = user.get("display_name") or user.get("username") or ""
    if label:
        line(f"User: {label}", level=1, font=MONO, size=SIZE_BODY)


def render_today(result):
    """Render today's spend / RPM / TPM block, if available."""
    today = result.get("today")
    if today is None:
        return
    sep(level=1)
    line("Today", level=1, color=COLOR_MUTED)
    line(f"Spent: {money_of(result, today.get('quota', 0))}", level=1, font=MONO, size=SIZE_BODY)
    rate = f"RPM {fmt_int(today.get('rpm', 0))}    TPM {fmt_int(today.get('tpm', 0))}"
    line(rate, level=1, font=MONO, size=SIZE_BODY)


def render_usage(result):
    """Render the spend sparkline and month-to-date total, if available."""
    series = result.get("series")
    month_total = result.get("month_total")
    if not series and month_total is None:
        return
    sep(level=1)
    line("Usage", level=1, color=COLOR_MUTED)
    if series:
        spark = f"Last {len(series)}d  {sparkline(series)}  {money_of(result, sum(series))}"
        line(spark, level=1, font=MONO, size=SIZE_BODY)
    if month_total is not None:
        line(f"Month   {money_of(result, month_total)}", level=1, font=MONO, size=SIZE_BODY)


def render_recent(result):
    """Render the recent-activity log rows, aligned model + cost."""
    logs = result.get("logs")
    if logs is None:
        line("Recent activity unavailable", level=1, color=COLOR_MUTED)
        return
    if not logs:
        return
    sep(level=1)
    line("Recent activity", level=1, color=COLOR_MUTED)
    models = [log.get("model_name") or LOG_TYPE_NAMES.get(log.get("type"), "log") for log in logs]
    width = align_width(models, NAME_CAP_MODEL)
    for log, model in zip(logs, models):
        line(f"{col(model, width)}  {money_of(result, log.get('quota', 0))}", level=1, font=MONO, size=SIZE_BODY)
        prompt = fmt_int(log.get("prompt_tokens", 0))
        completion = fmt_int(log.get("completion_tokens", 0))
        detail = f"{prompt}↑ {completion}↓ · {fmt_age(log.get('created_at'))}"
        line(detail, level=2, color=COLOR_MUTED, font=MONO, size=SIZE_DETAIL)


def render_tokens(result):
    """Render the API-token rows, aligned name + remaining balance."""
    tokens = result["tokens"]
    line(f"API Tokens ({len(tokens)})", level=1, color=COLOR_MUTED)
    names = [tok.get("name") or "(unnamed)" for tok in tokens]
    width = align_width(names, NAME_CAP_TOKEN)
    for tok, name in zip(tokens, names):
        status = tok.get("status", 1)
        balance = "∞" if tok.get("unlimited_quota") else money_of(result, tok.get("remain_quota", 0))
        mark = "" if status == 1 else "  ⏸"  # disabled/expired tokens get a pause glyph
        color = None if status == 1 else COLOR_MUTED
        line(f"{col(name, width)}  {balance}{mark}", level=1, color=color, font=MONO, size=SIZE_BODY)
        # Expiry countdown (expired_time == -1 means "never").
        expiry = tok.get("expired_time", -1)
        if status == 1 and expiry and expiry != -1:
            until = fmt_until(expiry)
            if until:
                line(f"expires {until}", level=2, color=COLOR_MUTED, font=MONO, size=SIZE_DETAIL)


def render_platform(result, display, name_width):
    """Render one platform as a top-level item plus its submenu."""
    if not result["ok"]:
        line(f"{col(result['name'], name_width)}  ⚠️", color=COLOR_BAD, font=MONO, size=SIZE_BODY)
        line(sanitize(result["error"]), level=1, color=COLOR_MUTED)
        if result["base_url"]:
            line("Open console", level=1, href=result["base_url"])
        return

    remaining = (result["self"] or {}).get("quota", 0)
    threshold = float(display.get("low_balance_threshold", 5.0))
    color = balance_color(remaining / result["unit"], threshold)

    # Top-level row: aligned name + balance, colored by the low-balance threshold.
    line(f"{col(result['name'], name_width)}  {money_of(result, remaining)}", color=color, font=MONO, size=SIZE_BODY)

    render_account(result)
    render_today(result)
    render_usage(result)
    render_recent(result)
    if result.get("tokens"):
        sep(level=1)
        render_tokens(result)

    sep(level=1)
    if result["base_url"]:
        line("Open console", level=1, href=result["base_url"])
    version = (result.get("status") or {}).get("version")
    if version:
        line(f"new-api {version}", level=1, color=COLOR_MUTED)


def render_menu_bar(results, display):
    """Render the always-visible menu bar header."""
    symbol = display.get("currency_symbol", "$")
    # Accept both the new short names and the v0.2 long aliases.
    aliases = {"total_balance": "total", "lowest_balance": "lowest", "platform_count": "count", "icon_only": "icon"}
    mode = aliases.get(display.get("menu_bar", "total"), display.get("menu_bar", "total"))
    ok_results = [res for res in results if res["ok"]]
    warn = " ⚠️" if any(not res["ok"] for res in results) else ""

    if mode == "icon":
        line(f"QuotaBar{warn}", sfimage=MENUBAR_ICON)
        return
    if mode == "count":
        line(f"{len(results)}{warn}", sfimage=MENUBAR_ICON)
        return
    if mode == "platform":
        target = display.get("menu_bar_platform", "")
        chosen = next((res for res in ok_results if res["name"] == target), None)
        if chosen:
            line(f"{chosen.get('symbol', symbol)}{platform_balance(chosen):.2f}{warn}", sfimage=MENUBAR_ICON)
            return
        # Configured platform missing/errored: fall through to total.
    if mode == "lowest" and ok_results:
        low = min(ok_results, key=platform_balance)
        label = f"{low['name']} {low.get('symbol', symbol)}{platform_balance(low):.2f}{warn}"
        line(label, sfimage=MENUBAR_ICON)
        return
    # total (default)
    if ok_results:
        total = sum(platform_balance(res) for res in ok_results)
        line(f"{symbol}{total:.2f}{warn}", sfimage=MENUBAR_ICON)
    else:
        line(f"QuotaBar{warn}", sfimage=MENUBAR_ICON)


def render(config):
    """Render the full menu (menu bar header + per-platform body + footer)."""
    display = config.get("display", {}) or {}
    platforms = [plat for plat in config.get("platforms", []) if plat.get("enabled", True)]

    if not platforms:
        line("QuotaBar", sfimage=MENUBAR_ICON)
        sep()
        line("No enabled platforms in config", color=COLOR_WARN)
        line("Edit config", bash="/usr/bin/open", param0="-t", param1=config_path(), terminal=False)
        return

    results = [fetch_platform(plat, display) for plat in platforms]

    render_menu_bar(results, display)

    sep()
    line("QuotaBar", color=COLOR_MUTED)
    name_width = align_width([res["name"] for res in results], NAME_CAP_PLATFORM)
    for res in results:
        render_platform(res, display, name_width)

    # ---- footer: total balance and today's usage on separate lines ----
    symbol = display.get("currency_symbol", "$")
    ok_results = [res for res in results if res["ok"]]
    sep()
    if ok_results:
        total = sum(platform_balance(res) for res in ok_results)
        line(f"Total balance: {symbol}{total:.2f}", font=MONO, size=SIZE_BODY)
        today_results = [res for res in ok_results if res.get("today") is not None]
        if today_results:
            today_total = sum(
                res["today"].get("quota", 0) / res.get("unit", DEFAULT_QUOTA_PER_UNIT) for res in today_results
            )
            line(f"Today usage: {symbol}{today_total:.2f}", font=MONO, size=SIZE_BODY)
    line("Refresh", refresh=True)
    line("Edit config", bash="/usr/bin/open", param0="-t", param1=config_path(), terminal=False)
    line("Documentation", href=REPO_URL)
    line(f"QuotaBar v{PLUGIN_VERSION}", color=COLOR_MUTED)


# --------------------------------------------------------------------------- #
# Entry point                                                                 #
# --------------------------------------------------------------------------- #


def main(argv):
    """Plugin entry point: handle --init, then render the menu."""
    if "--init" in argv:
        path = write_example_config()
        print(f"Wrote example config to {path}")
        return 0

    config, error = load_config()
    if config is None:
        render_no_config(error)
        return 0

    try:
        render(config)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        # Never let the menu bar go blank: surface the error as a menu instead.
        line("QuotaBar ⚠️", sfimage=MENUBAR_ICON)
        sep()
        line("Plugin error", color=COLOR_BAD)
        line(sanitize(exc), color=COLOR_MUTED)
        line("Refresh", refresh=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
