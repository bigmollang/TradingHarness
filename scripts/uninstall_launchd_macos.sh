#!/usr/bin/env bash
set -euo pipefail

# Uninstall TradingHarness LaunchAgent on macOS.
# Usage: bash scripts/uninstall_launchd_macos.sh

LABEL="com.tradingharness.autocycle"
PLIST_PATH="$HOME/Library/LaunchAgents/${LABEL}.plist"
UID_NUM="$(id -u)"

launchctl bootout "gui/${UID_NUM}" "$PLIST_PATH" 2>/dev/null || true
if [[ -f "$PLIST_PATH" ]]; then
  rm -f "$PLIST_PATH"
  echo "[TradingHarness] Removed $PLIST_PATH"
else
  echo "[TradingHarness] Plist not found ($PLIST_PATH); LaunchAgent unloaded if active."
fi
