#!/usr/bin/env bash
set -euo pipefail

# Install TradingHarness 15-minute background scheduler on macOS (launchd).
# Usage: bash scripts/install_launchd_macos.sh

HARNESS_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="$HARNESS_ROOT/M01_Scraper/.venv"
PYTHON_BIN="$VENV_DIR/bin/python"
REQ_FILE="$HARNESS_ROOT/M01_Scraper/requirements-libs.txt"
ENV_FILE="$HARNESS_ROOT/M01_Scraper/.env"
LABEL="com.tradingharness.autocycle"
PLIST_PATH="$HOME/Library/LaunchAgents/${LABEL}.plist"
LOG_DIR="$HARNESS_ROOT/logs"

echo "[TradingHarness] Root: $HARNESS_ROOT"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "[ERROR] This script is intended for macOS (Darwin) only." >&2
  exit 1
fi

# 1. Ensure macOS Python venv & dependencies
if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "[TradingHarness] Creating Python venv at $VENV_DIR ..."
  python3 -m venv "$VENV_DIR"
fi

if [[ -f "$REQ_FILE" ]]; then
  echo "[TradingHarness] Installing/verifying dependencies from requirements-libs.txt ..."
  "$PYTHON_BIN" -m pip install --upgrade pip >/dev/null
  "$PYTHON_BIN" -m pip install -r "$REQ_FILE" >/dev/null
fi

if [[ ! -f "$ENV_FILE" ]]; then
  echo "[WARNING] $ENV_FILE not found. Copy M01_Scraper/.env.example and configure API keys before live trading."
fi

# 2. Prepare LaunchAgent plist (runs every 900s = 15 minutes)
mkdir -p "$HOME/Library/LaunchAgents" "$LOG_DIR"

cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>

  <key>ProgramArguments</key>
  <array>
    <string>${PYTHON_BIN}</string>
    <string>-B</string>
    <string>${HARNESS_ROOT}/scripts/scheduled_cycle.py</string>
    <string>--live-trade</string>
  </array>

  <key>WorkingDirectory</key>
  <string>${HARNESS_ROOT}</string>

  <key>StartInterval</key>
  <integer>900</integer>

  <key>RunAtLoad</key>
  <false/>

  <key>StandardOutPath</key>
  <string>${LOG_DIR}/launchd_stdout.log</string>

  <key>StandardErrorPath</key>
  <string>${LOG_DIR}/launchd_stderr.log</string>
</dict>
</plist>
EOF

# 3. Reload LaunchAgent cleanly
UID_NUM="$(id -u)"
launchctl bootout "gui/${UID_NUM}" "$PLIST_PATH" 2>/dev/null || true
launchctl bootstrap "gui/${UID_NUM}" "$PLIST_PATH"

echo "[TradingHarness] Installed and loaded LaunchAgent: $LABEL"
echo "  Plist: $PLIST_PATH"
echo "  Interval: 900s (15 min)"
echo "  Verify: launchctl print gui/${UID_NUM}/${LABEL}"
echo "  Uninstall: bash scripts/uninstall_launchd_macos.sh"
echo ""
echo "[IMPORTANT] Do NOT run this scheduler simultaneously with the Windows Task Scheduler on a shared cloud-synced folder."
