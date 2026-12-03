#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# <xbar.title>QuotaBar</xbar.title>
# <xbar.version>v0.5.0</xbar.version>
# <xbar.author>Super Lee</xbar.author>
# <xbar.author.github>superpung</xbar.author.github>
# <xbar.desc>Monitor quota and usage across new-api and custom platforms in the macOS menu bar.</xbar.desc>
# <xbar.dependencies>python3</xbar.dependencies>
# <xbar.abouturl>https://github.com/superpung/QuotaBar</xbar.abouturl>
#
# <swiftbar.hideRunInTerminal>true</swiftbar.hideRunInTerminal>
# <swiftbar.hideLastUpdated>false</swiftbar.hideLastUpdated>
# <swiftbar.hideAbout>true</swiftbar.hideAbout>
# <swiftbar.hideDisablePlugin>true</swiftbar.hideDisablePlugin>
# <swiftbar.hideSwiftBar>true</swiftbar.hideSwiftBar>
# <swiftbar.environment>[QUOTABAR_CONFIG=]</swiftbar.environment>
"""QuotaBar — a single-file SwiftBar plugin for new-api and custom platforms.

Each provider fetches account data from its management API. The file is
self-contained so installation in SwiftBar consists of copying one file.
"""

import hashlib
import http.client
import json
import math
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import partial
from pathlib import Path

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
        "menu_bar": "recent",  # recent | total | platform | lowest | count | icon
        "menu_bar_platform": "",  # platform name to show when menu_bar == "platform"
        "currency_symbol": "$",
        "low_balance_threshold": 5.0,  # warn (orange) below this currency value
        "recent_logs": 5,  # recent log rows per platform (0 hides the rows)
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
        },
        {"type": "aihubmix", "name": "AIHubMix", "enabled": False},
        {"type": "deepseek", "name": "DeepSeek", "enabled": False},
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
# Management API clients                                                     #
# --------------------------------------------------------------------------- #


class ApiError(Exception):
    """A failed management-API request (transport, HTTP, or business error)."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def api_request(base_url, route, params):
    url = base_url.rstrip("/") + route
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, method="GET")
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", f"QuotaBar/{PLUGIN_VERSION}")
    return req


def request_json(req, open_url, *, show_error_details=True):
    """Read a JSON object from a provider API."""
    try:
        with open_url(req, timeout=HTTP_TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise ApiError(f"HTTP {exc.code}", status=exc.code) from exc
    except (http.client.HTTPException, OSError) as exc:
        message = str(getattr(exc, "reason", exc)) if show_error_details else "Connection failed"
        raise ApiError(message) from exc

    try:
        body = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ApiError("non-JSON response") from exc

    if not isinstance(body, dict):
        raise ApiError("invalid API response")
    return body


def request_data(req, open_url, *, show_error_details=True):
    """Return the data from a management API response envelope."""
    body = request_json(req, open_url, show_error_details=show_error_details)
    if body.get("success") is not True:
        message = body.get("message") if show_error_details else None
        raise ApiError(message or "request failed")
    return body.get("data")


def api_get(platform, route, params=None):
    """GET a new-api management endpoint and return its data."""
    req = api_request(platform["base_url"], route, params)
    req.add_header("Authorization", str(platform["access_token"]))
    req.add_header("New-Api-User", str(platform["user_id"]))
    return request_data(req, urllib.request.urlopen)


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


def latest_activity(rows, field):
    """Find the latest valid Unix timestamp in a provider's activity records."""
    if not isinstance(rows, list):
        return 0
    newest = 0
    now = time.time()
    for row in rows:
        try:
            value = row[field]
            if isinstance(value, bool):
                continue
            timestamp = int(value)
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if newest < timestamp <= now:
            newest = timestamp
    return newest


def fetch_new_api(platform, display, result):
    """Fill the platform result from the new-api management API."""
    for field in ("base_url", "user_id", "access_token"):
        if not platform.get(field):
            raise ApiError(f"config missing '{field}'")

    # Public status (version + currency settings); auto-detects display values.
    status = try_get(platform, "/api/status")
    result["unit"], result["symbol"], result["name"] = resolve_unit_symbol_name(platform, status, display)
    if status and status.get("version"):
        result["version_label"] = f"new-api {status['version']}"

    # Current user is the only fatal call.
    account = api_get(platform, "/api/user/self")
    if not isinstance(account, dict):
        raise ApiError("invalid account response")
    result["account"] = account

    start_ts, end_ts = day_bounds(0)
    result["today"] = try_get(
        platform, "/api/log/self/stat", {"type": 2, "start_timestamp": start_ts, "end_timestamp": end_ts}
    )
    usage = fetch_usage(platform, display)
    result["series"] = usage["series"] if usage else None
    result["month_total"] = usage["month_total"] if usage else None
    log_count = int(display.get("recent_logs", 5))
    logs = fetch_items(platform, "/api/log/self", {"p": 1, "page_size": max(1, log_count), "type": 2})
    result["logs"] = logs if log_count > 0 else []
    last_used = latest_activity(logs, "created_at")
    show_tokens = display.get("show_tokens", True)
    tokens = fetch_items(
        platform, "/api/token/", {"p": 1, "size": 100}, enabled=show_tokens or not last_used
    )
    result["tokens"] = tokens if show_tokens else []
    result["last_used"] = last_used or latest_activity(tokens, "accessed_time")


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
# AIHubMix provider                                                           #
# --------------------------------------------------------------------------- #

AIHUBMIX_CONSOLE = "https://console.aihubmix.com"
AIHUBMIX_KEY_LIMIT = 100
AIHUBMIX_MODEL_TTL = 6 * 3600


def aihubmix_credentials(platform):
    """Use the same default Manage Key sources as the official CLI."""
    path = platform.get("credentials_file") or "~/.aihubmix/config.json"
    try:
        saved = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}

    env_name = platform.get("token_env")
    if env_name:
        token = os.environ.get(env_name, "")
        if not token.strip():
            raise ApiError(f"Set the Manage Key environment variable {env_name}")
    elif platform.get("credentials_file"):
        token = saved.get("token")
    else:
        token = os.environ.get("AIHUBMIX_TOKEN", "").strip() or saved.get("token")
    if not isinstance(token, str) or not token.strip():
        raise ApiError("Manage Key missing. Run aihubmix login or configure credentials.")

    base_url = (platform.get("base_url") or saved.get("base_url") or "https://aihubmix.com").rstrip("/")
    url = urllib.parse.urlsplit(base_url)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ApiError("AIHubMix base_url must be an HTTPS API URL")
    return base_url, token.strip()


def aihubmix_get(base_url, token, open_url, route, params=None):
    req = api_request(base_url, route, params)
    # The official CLI uses the raw Manage Key. Keep it off redirect requests.
    req.add_unredirected_header("Authorization", token)
    req.add_header("Content-Type", "application/json")
    return request_data(req, open_url, show_error_details=False)


def finite_amount(value):
    number = float(value)
    if isinstance(value, bool) or not math.isfinite(number):
        raise ValueError("Invalid amount")
    return number


def aihubmix_integer(value):
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Invalid integer") from exc
    if not number.is_finite() or number.copy_abs() >= 10**19 or number != number.to_integral_value():
        raise ValueError("Invalid integer")
    return int(number)


def aihubmix_fields(data, fields):
    """Whitelist display fields before data reaches the menu or cache."""
    if not isinstance(data, dict):
        raise ValueError("Invalid AIHubMix data")
    return {key: convert(data[key]) for key, convert in fields.items() if data.get(key) is not None}


def aihubmix_account(data):
    account = aihubmix_fields(data, {
        "quota": finite_amount, "used_quota": finite_amount,
        "quota_remind_threshold": finite_amount, "request_count": aihubmix_integer,
        "status": aihubmix_integer, "username": sanitize, "display_name": sanitize, "group": sanitize,
    })
    if "quota" not in account or account.get("request_count", 0) < 0:
        raise ValueError("Invalid account data")
    if isinstance(data.get("notify"), bool):
        account["notify"] = data["notify"]
    return account


def aihubmix_tokens(data):
    if not isinstance(data, list):
        raise ValueError("Invalid token list")
    tokens = []
    for item in data[:AIHUBMIX_KEY_LIMIT]:
        token = aihubmix_fields(item, {
            "name": sanitize, "status": aihubmix_integer, "expired_time": aihubmix_integer,
            "accessed_time": aihubmix_integer, "used_quota": finite_amount,
            "remain_quota": finite_amount, "models": sanitize,
        })
        token["unlimited_quota"] = item.get("unlimited_quota") is True or token.get("remain_quota") == -1
        tokens.append(token)
    return sorted(tokens, key=lambda token: token.get("used_quota", 0), reverse=True)


def aihubmix_model_count(data):
    if not isinstance(data, list) or any(not isinstance(row, dict) or not isinstance(row.get("model"), str)
                                         for row in data):
        raise ValueError("Invalid model list")
    return len({row["model"] for row in data})


def aihubmix_cache_path(base_url, token):
    # Scope cached account data to the credential and server that produced it.
    key = hashlib.sha256(json.dumps([base_url, token]).encode()).hexdigest()
    root = os.environ.get("SWIFTBAR_PLUGIN_CACHE_PATH") or os.environ.get("XDG_CACHE_HOME")
    root = Path(root).expanduser() if root else Path.home() / "Library" / "Caches"
    return root / "quotabar" / f"aihubmix-{key}.json"


def load_aihubmix_cache(path):
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    cache = {}
    if isinstance(saved, dict):
        for key, convert in (("account", aihubmix_account), ("tokens", aihubmix_tokens),
                             ("model_count", aihubmix_integer)):
            try:
                entry = saved[key]
                updated = float(entry["updated"])
                if 0 < updated <= time.time():
                    cache[key] = {"data": convert(entry["data"]), "updated": updated}
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
    return cache


def save_aihubmix_cache(path, cache):
    temp_path = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            temp_path = Path(handle.name)
            json.dump(cache, handle)
        temp_path.replace(path)
    except OSError:
        pass  # A cache failure should not hide a live result.
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def fetch_aihubmix_detail(get, route, params, convert):
    try:
        data = convert(get(route, params))
    except (ValueError, TypeError, OverflowError) as exc:
        raise ApiError("invalid AIHubMix response") from exc
    return {"data": data, "updated": time.time()}


def collect_aihubmix_details(get, cache, result):
    details = {
        "model_count": ("/api/user/available_models", None, aihubmix_model_count),
        "tokens": ("/api/token/", {"num": AIHUBMIX_KEY_LIMIT}, aihubmix_tokens),
    }
    models = cache.get("model_count")
    if models and time.time() - models["updated"] < AIHUBMIX_MODEL_TTL:
        result["model_count"] = models["data"]
        details.pop("model_count")
    with ThreadPoolExecutor(max_workers=len(details)) as pool:
        pending = {field: pool.submit(fetch_aihubmix_detail, get, *request) for field, request in details.items()}
        for field, future in pending.items():
            try:
                cache[field] = future.result()
            except ApiError as exc:
                if exc.status in (401, 403):
                    cache.pop(field, None)
                result[f"{field}_cached"] = field in cache
            result[field] = cache[field]["data"] if field in cache else None


def fetch_aihubmix(platform, display, result):
    """Fill the platform result from AIHubMix's read-only CLI endpoints."""
    result.update(name=platform.get("name") or "AIHubMix", console_url=AIHUBMIX_CONSOLE,
                  unit=DEFAULT_QUOTA_PER_UNIT, symbol="$", tokens_limit=AIHUBMIX_KEY_LIMIT,
                  links=[("Manage Key settings", AIHUBMIX_CONSOLE + "/setting"),
                         ("AIHubMix CLI help", "https://docs.aihubmix.com/cn/api/aihubmix-cli")])
    base_url, token = aihubmix_credentials(platform)
    open_url = urllib.request.urlopen
    proxy = platform.get("proxy_url")
    if proxy:
        open_url = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})).open
    get = partial(aihubmix_get, base_url, token, open_url)
    cache_path = aihubmix_cache_path(base_url, token)
    cache = load_aihubmix_cache(cache_path)
    cached_account = cache.get("account")
    try:
        account = fetch_aihubmix_detail(get, "/api/user/self", None, aihubmix_account)
    except ApiError as exc:
        if exc.status == 401:
            raise ApiError("Manage Key expired or invalid. Run aihubmix login.") from exc
        if exc.status == 403:
            raise ApiError("Manage Key lacks account access.") from exc
        if cached_account is None:
            raise
        result["account"] = cached_account["data"]
        result["warning"] = f"{exc}. Showing cached account ({fmt_age(cached_account['updated'])})."
        for field in ("tokens", "model_count"):
            entry = cache.get(field)
            result[field] = entry["data"] if entry else None
            result[f"{field}_cached"] = entry is not None
    else:
        result["account"] = account["data"]
        if cached_account and cached_account["data"].get("username") != account["data"].get("username"):
            cache = {}
        cache["account"] = account
        collect_aihubmix_details(get, cache, result)
        save_aihubmix_cache(cache_path, cache)

    result["last_used"] = latest_activity(result.get("tokens"), "accessed_time")
    if not display.get("show_tokens", True):
        result.pop("tokens", None)


DEEPSEEK_CURRENCY_SYMBOLS = {"USD": "$", "CNY": "¥"}


def fetch_deepseek(platform, _display, result):
    """Fill the platform result from DeepSeek's official balance endpoint."""
    result.update(name=platform.get("name") or "DeepSeek", console_url="https://platform.deepseek.com/")
    key = platform.get("api_key") or os.environ.get("DEEPSEEK_API_KEY", "")
    if not isinstance(key, str) or not key.strip():
        raise ApiError("Set DEEPSEEK_API_KEY or configure api_key")

    req = api_request("https://api.deepseek.com", "/user/balance", None)
    req.add_unredirected_header("Authorization", f"Bearer {key.strip()}")
    try:
        data = request_json(req, urllib.request.urlopen, show_error_details=False)
    except ApiError as exc:
        if exc.status in (401, 403):
            raise ApiError("DeepSeek rejected the API key") from exc
        raise

    available, infos = data.get("is_available"), data.get("balance_infos")
    if not isinstance(available, bool) or not isinstance(infos, list):
        raise ApiError("Invalid DeepSeek balance response")
    balances, granted, topped_up = {}, {}, {}
    try:
        for info in infos:
            symbol = DEEPSEEK_CURRENCY_SYMBOLS[info["currency"]]
            if symbol in balances:
                raise ValueError("Duplicate currency")
            balances[symbol] = finite_amount(info["total_balance"])
            if info.get("granted_balance") is not None:
                granted[symbol] = finite_amount(info["granted_balance"])
            if info.get("topped_up_balance") is not None:
                topped_up[symbol] = finite_amount(info["topped_up_balance"])
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ApiError("Invalid DeepSeek balance response") from exc
    result["balances"] = balances
    result["account"] = {"available": available, "granted_balances": granted, "topped_up_balances": topped_up}


# All adapters populate the result fields consumed by the shared menu.
PLATFORM_FETCHERS = {"new-api": fetch_new_api, "aihubmix": fetch_aihubmix, "deepseek": fetch_deepseek}


def fetch_platform(platform, display):
    """Dispatch by type and contain configuration and data errors to one platform."""
    if not isinstance(platform, dict):
        return {"name": "Platform", "ok": False, "error": "Platform config must be an object"}
    kind = platform.get("type", "new-api")
    result = {
        "name": sanitize(platform.get("name") or platform.get("base_url") or kind) or "Platform",
        "console_url": platform.get("base_url") if kind == "new-api" else None,
        "ok": False,
    }
    fetch = PLATFORM_FETCHERS.get(kind) if isinstance(kind, str) else None
    if fetch is None:
        return dict(result, error=f"Unsupported platform type: {sanitize(kind)}")
    try:
        fetch(platform, display, result)
        if not all(math.isfinite(value) for value in balance_amounts(result).values()):
            raise ValueError("Invalid balance")
    except ApiError as exc:
        result["error"] = str(exc)
    except (AttributeError, KeyError, OSError, TypeError, ValueError, ZeroDivisionError, OverflowError):
        result["error"] = "Invalid platform configuration or API data"
    else:
        result["name"] = sanitize(result["name"])
        result["ok"] = True
    return result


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


def balance_color(remaining, threshold):
    """Pick the color for a balance based on the low-balance threshold."""
    if remaining <= 0:
        return COLOR_BAD
    return COLOR_OK if remaining >= threshold else COLOR_WARN


def balance_amounts(result):
    """Remaining amounts by display currency for one platform."""
    if "balances" in result:
        return result["balances"]
    amount = result["account"].get("quota", 0) / result.get("unit", DEFAULT_QUOTA_PER_UNIT)
    return {result.get("symbol", "$"): amount}


def total_amounts(results):
    totals = defaultdict(float)
    for result in results:
        for symbol, amount in balance_amounts(result).items():
            totals[symbol] += amount
    return totals


def format_amounts(amounts, fixed_cents=False):
    if fixed_cents:
        labels = (f"{symbol}{amount:.2f}" for symbol, amount in amounts.items())
    else:
        labels = (fmt_money(amount, 1, symbol) for symbol, amount in amounts.items())
    return " · ".join(labels) or "—"


def lowest_balance_platform(results, preferred_symbol):
    amounts = [(result, balance_amounts(result)) for result in results]
    symbols = dict.fromkeys(symbol for _, balances in amounts for symbol in balances)
    symbol = preferred_symbol if preferred_symbol in symbols else next(iter(symbols), None)
    if symbol is None:
        return None
    return min(((result, balances[symbol]) for result, balances in amounts if symbol in balances),
               key=lambda item: item[1])[0]


def platform_abbreviation(name):
    """Use initials for names like 4Router and a short prefix for single words."""
    if name.startswith(("http://", "https://")):
        try:
            host = urllib.parse.urlsplit(name).hostname or ""
        except ValueError:
            host = ""
        name = next((label for label in host.split(".") if label and label not in ("www", "api")), host)
    name = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name)
    parts = re.findall(r"[^\W\d_]+|\d+", name)
    if not parts:
        return "QB"
    if len(parts) == 1:
        word = parts[0].upper()
        return word[:3 if word.isascii() else 2]
    return "".join(part if part.isdecimal() else part[0].upper() for part in parts)[:4]


def render_no_config(error):
    """Render the setup screen shown when no (valid) config exists."""
    line("QuotaBar")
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
    user = result["account"]
    line(f"Remaining: {format_amounts(balance_amounts(result))}", level=1, font=MONO, size=SIZE_BODY)
    for label, field in (("Granted balance", "granted_balances"), ("Topped-up balance", "topped_up_balances")):
        amounts = user.get(field)
        if amounts:
            line(f"{label}: {format_amounts(amounts)}", level=1, font=MONO, size=SIZE_BODY)
    if user.get("available") is False:
        line("Insufficient balance for API calls", level=1, color=COLOR_BAD)
    used, requests = user.get("used_quota"), user.get("request_count")
    if used is not None:
        line(f"Used: {money_of(result, used)}", level=1, font=MONO, size=SIZE_BODY)
    if requests is not None:
        line(f"Requests: {fmt_int(requests)}", level=1, font=MONO, size=SIZE_BODY)
    group = user.get("group", "")
    if group:
        line(f"Group: {group}", level=1, font=MONO, size=SIZE_BODY)
    label = user.get("display_name") or user.get("username") or ""
    if label:
        line(f"User: {label}", level=1, font=MONO, size=SIZE_BODY)
    if user.get("status", 1) != 1:
        line("Account inactive", level=1, color=COLOR_BAD)
    if user.get("quota_remind_threshold") is not None:
        threshold = money_of(result, user["quota_remind_threshold"])
        line(f"Low balance alert: {threshold}", level=1, color=COLOR_MUTED)
    if isinstance(user.get("notify"), bool):
        enabled = "on" if user["notify"] else "off"
        line(f"Email alerts: {enabled}", level=1, color=COLOR_MUTED)
    if "model_count" in result:
        count = result["model_count"]
        label = "Model list unavailable" if count is None else f"Available models: {fmt_int(count)}"
        if result.get("model_count_cached"):
            label += " · cached"
        line(label, level=1, color=COLOR_MUTED)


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
    logs = result.get("logs", [])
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
    if tokens is None:
        line("API tokens unavailable", level=1, color=COLOR_MUTED)
        return
    count = f"{len(tokens)}+" if len(tokens) == result.get("tokens_limit") else str(len(tokens))
    cache_label = " · cached" if result.get("tokens_cached") else ""
    line(f"API Tokens ({count}){cache_label}", level=1, color=COLOR_MUTED)
    names = [tok.get("name") or "(unnamed)" for tok in tokens]
    width = align_width(names, NAME_CAP_TOKEN)
    for tok, name in zip(tokens, names):
        status = tok.get("status", 1)
        try:
            expiry = int(tok.get("expired_time", -1))
        except (TypeError, ValueError, OverflowError):
            expiry = -1
        quota = tok.get("remain_quota")
        unlimited = tok.get("unlimited_quota", False)
        balance = "∞" if unlimited else money_of(result, quota)
        mark, color = token_state(status, expiry, None if unlimited else quota)
        line(f"{col(name, width)}  {balance}{mark}", level=1, color=color, font=MONO, size=SIZE_BODY)
        if expiry > 0:
            until = fmt_until(expiry)
            if until and until != "expired":
                line(f"expires {until}", level=2, color=COLOR_MUTED, font=MONO, size=SIZE_DETAIL)
        if tok.get("used_quota") is not None:
            line(f"Used: {money_of(result, tok['used_quota'])}", level=2, color=COLOR_MUTED)
        accessed = tok.get("accessed_time") or 0
        if accessed > 0:
            line(f"Last used: {fmt_age(accessed)}", level=2, color=COLOR_MUTED)
        if tok.get("models"):
            line(f"Models: {tok['models']}", level=2, color=COLOR_MUTED, length=65)


def token_state(status, expiry, remaining):
    now = time.time()
    if status == 3 or 0 < expiry <= now:
        return " · expired", COLOR_BAD
    if status == 4 or (status == 1 and remaining is not None and remaining <= 0):
        return " · exhausted", COLOR_BAD
    if status != 1:
        return "  ⏸", COLOR_MUTED
    if now < expiry <= now + 7 * 86400:
        return " · expiring soon", COLOR_WARN
    return "", None


def render_platform_links(result):
    if result.get("console_url"):
        line("Open console", level=1, href=result["console_url"])
    for label, url in result.get("links", []):
        line(label, level=1, href=url)
    if result.get("version_label"):
        line(result["version_label"], level=1, color=COLOR_MUTED)


def render_platform(result, display, name_width):
    """Render one platform as a top-level item plus its submenu."""
    if not result["ok"]:
        line(f"{col(result['name'], name_width)}  ⚠️", color=COLOR_BAD, font=MONO, size=SIZE_BODY)
        line(sanitize(result["error"]), level=1, color=COLOR_MUTED)
        render_platform_links(result)
        return

    account = result["account"]
    balances = balance_amounts(result)
    threshold = float(display.get("low_balance_threshold", 5.0))
    if account.get("quota_remind_threshold") is not None:
        threshold = max(0, account["quota_remind_threshold"]) / result["unit"]
    color = balance_color(max(balances.values(), default=0), threshold)
    if account.get("status", 1) != 1 or account.get("available") is False:
        color = COLOR_BAD
    warning = result.get("warning")
    if warning and color == COLOR_OK:
        color = COLOR_WARN

    # Top-level row: aligned name + balance, colored by the low-balance threshold.
    mark = " ⚠️" if warning else ""
    line(f"{col(result['name'], name_width)}  {format_amounts(balances)}{mark}",
         color=color, font=MONO, size=SIZE_BODY)
    if warning:
        line(warning, level=1, color=COLOR_WARN)
    try:
        render_account(result)
        render_today(result)
        render_usage(result)
        render_recent(result)
        if "tokens" in result and result["tokens"] != []:
            sep(level=1)
            render_tokens(result)
    except (AttributeError, OverflowError, TypeError, ValueError):
        line("Platform details contain invalid data", level=1, color=COLOR_WARN)

    sep(level=1)
    render_platform_links(result)


def render_menu_bar(results, display):
    """Render the always-visible menu bar header."""
    symbol = display.get("currency_symbol", "$")
    # Accept both the new short names and the v0.2 long aliases.
    aliases = {"total_balance": "total", "lowest_balance": "lowest", "platform_count": "count", "icon_only": "icon"}
    mode = display.get("menu_bar", "recent")
    mode = aliases.get(mode, mode)
    ok_results = [res for res in results if res["ok"]]
    warn = " ⚠️" if any(not res["ok"] or res.get("warning") for res in results) else ""

    if mode == "icon":
        line(f"QuotaBar{warn}")
        return
    if mode == "count":
        line(f"{len(results)}{warn}")
        return

    chosen = None
    if mode == "recent" and ok_results:
        chosen = ok_results[0]
    elif mode == "platform":
        target = display.get("menu_bar_platform", "")
        chosen = next((res for res in ok_results if res["name"] == target), None)
    elif mode == "lowest" and ok_results:
        chosen = lowest_balance_platform(ok_results, symbol)

    if chosen:
        abbreviation = platform_abbreviation(chosen["name"])
        balance = format_amounts(balance_amounts(chosen), fixed_cents=True)
        line(f"{abbreviation} {balance}{warn}")
    elif ok_results:
        total = format_amounts(total_amounts(ok_results), fixed_cents=True)
        line(f"{total}{warn}")
    else:
        line(f"QuotaBar{warn}")


def render(config):
    """Render the full menu (menu bar header + per-platform body + footer)."""
    display = config.get("display", {}) or {}
    platforms = [plat for plat in config.get("platforms", [])
                 if not isinstance(plat, dict) or plat.get("enabled", True)]

    if not platforms:
        line("QuotaBar")
        sep()
        line("No enabled platforms in config", color=COLOR_WARN)
        line("Edit config", bash="/usr/bin/open", param0="-t", param1=config_path(), terminal=False)
        return

    results = [fetch_platform(plat, display) for plat in platforms]
    results.sort(key=lambda result: result.get("last_used", 0), reverse=True)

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
        total = format_amounts(total_amounts(ok_results), fixed_cents=True)
        line(f"Total balance: {total}", font=MONO, size=SIZE_BODY)
        today_results = [res for res in ok_results if res.get("today") is not None]
        if today_results:
            try:
                today_total = sum(res["today"].get("quota", 0) / res["unit"] for res in today_results)
            except (AttributeError, TypeError):
                line("Today usage unavailable", color=COLOR_MUTED)
            else:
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
        line("QuotaBar ⚠️")
        sep()
        line("Plugin error", color=COLOR_BAD)
        line(sanitize(exc), color=COLOR_MUTED)
        line("Refresh", refresh=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
