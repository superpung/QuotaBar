#!/bin/bash
#
# QuotaBar one-click installer.
#
# Usage (recommended):
#   curl -fsSL https://github.com/superpung/QuotaBar/releases/latest/download/install.sh | bash
#
# or download install.sh from the release page and run:
#   bash install.sh
#
# It installs the QuotaBar SwiftBar plugin into your SwiftBar plugin folder,
# scaffolds a config and refreshes SwiftBar. Re-running upgrades in place; it
# never overwrites an existing config.
#
# Optional environment overrides:
#   QUOTABAR_REFRESH      refresh interval baked into the plugin filename (default: 5m)
#   QUOTABAR_PLUGIN_URL   override the plugin download URL (advanced / testing)
#
set -euo pipefail

REPO="superpung/QuotaBar"
REFRESH="${QUOTABAR_REFRESH:-5m}"
PLUGIN_URL="${QUOTABAR_PLUGIN_URL:-https://github.com/${REPO}/releases/latest/download/quotabar.5m.py}"
PLUGIN_NAME="quotabar.${REFRESH}.py"
SWIFTBAR_BUNDLE_ID="com.ameba.SwiftBar"

info() { printf '\033[1;34m==>\033[0m %s\n' "$1"; }
die()  { printf '\033[1;31merror:\033[0m %s\n' "$1" >&2; exit 1; }

# 1. Sanity checks ----------------------------------------------------------
[ "$(uname -s)" = "Darwin" ] || die "QuotaBar runs on macOS only."
command -v curl >/dev/null 2>&1 || die "curl is required but was not found."
command -v python3 >/dev/null 2>&1 || \
  die "python3 is required. Install the Xcode Command Line Tools: xcode-select --install"

# 2. Ensure SwiftBar is installed -------------------------------------------
if [ ! -d "/Applications/SwiftBar.app" ] && ! osascript -e 'id of app "SwiftBar"' >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then
    info "SwiftBar not found — installing it with Homebrew…"
    brew install --cask swiftbar
  else
    die "SwiftBar is not installed. Get it from https://github.com/swiftbar/SwiftBar (or 'brew install --cask swiftbar'), then re-run."
  fi
fi

# 3. Resolve the SwiftBar plugin directory ----------------------------------
plugin_dir="$(defaults read "$SWIFTBAR_BUNDLE_ID" PluginDirectory 2>/dev/null || true)"
configured_dir=1
if [ -z "$plugin_dir" ]; then
  plugin_dir="$HOME/Library/Application Support/SwiftBar/Plugins"
  info "No SwiftBar plugin folder is set yet — using $plugin_dir"
  defaults write "$SWIFTBAR_BUNDLE_ID" PluginDirectory "$plugin_dir"
  configured_dir=0
fi
mkdir -p "$plugin_dir"

# 4. Download and validate the plugin ---------------------------------------
info "Downloading the latest QuotaBar plugin…"
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
curl -fsSL "$PLUGIN_URL" -o "$tmp" || die "Could not download the plugin from $PLUGIN_URL"
python3 -c "import ast,sys; ast.parse(open(sys.argv[1], encoding='utf-8').read())" "$tmp" \
  || die "The downloaded file is not valid Python — aborting."

# Remove any earlier QuotaBar plugin (possibly under a different interval name)
# so SwiftBar doesn't end up showing two menu-bar items.
find "$plugin_dir" -maxdepth 1 -name 'quotabar.*.py' -delete 2>/dev/null || true

dest="$plugin_dir/$PLUGIN_NAME"
mv "$tmp" "$dest"
trap - EXIT
chmod +x "$dest"
info "Installed the plugin → $dest"

# 5. Scaffold a config (never overwrites an existing one) -------------------
config="${XDG_CONFIG_HOME:-$HOME/.config}/quotabar/config.json"
if [ -f "$config" ]; then
  info "Kept your existing config → $config"
  fresh_config=0
else
  python3 "$dest" --init >/dev/null
  info "Created a starter config → $config"
  fresh_config=1
fi

# 6. (Re)launch and refresh SwiftBar ----------------------------------------
# If we just set the plugin folder, SwiftBar must relaunch to pick it up.
if [ "$configured_dir" -eq 0 ] && pgrep -x SwiftBar >/dev/null 2>&1; then
  osascript -e 'quit app "SwiftBar"' >/dev/null 2>&1 || true
  sleep 1
fi
open -a SwiftBar >/dev/null 2>&1 || true
sleep 1
open "swiftbar://refreshallplugins" >/dev/null 2>&1 || true

# 7. Done -------------------------------------------------------------------
echo
info "QuotaBar is installed 🎉"
if [ "$fresh_config" -eq 1 ]; then
  cat <<EOF

Next, add at least one platform to your config so it appears in the menu bar:
  base_url      e.g. https://relay.example.com
  user_id       your numeric user id (console settings page)
  access_token  a System Access Token (personal settings → Generate System Access Token)

Opening the config now…
EOF
  open -t "$config" >/dev/null 2>&1 || true
else
  echo "Edit your platforms any time from the menu: QuotaBar → Edit config."
fi
