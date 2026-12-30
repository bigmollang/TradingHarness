"""SM01_Geographic Standalone Desktop Application.

Launches SM01_Geographic as a dedicated Windows desktop window (Edge/Chrome App mode)
with an embedded, lifecycle-managed data bridge (auto-starts on an ephemeral local
port and shuts down cleanly when the app window closes).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from server import GeoHandler  # noqa: E402


def _find_app_runtime() -> str | None:
    """Locate Microsoft Edge or Google Chrome executable for native --app window mode."""
    candidates = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in candidates:
        if path and Path(path).is_file():
            return path
    for name in ("msedge.exe", "chrome.exe"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _show_error_dialog(title: str, message: str) -> None:
    """Show a native Tkinter error dialog if no window runtime is found."""
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(title, message)
        root.destroy()
    except Exception:
        print(f"[{title}] {message}", file=sys.stderr)


def run_desktop_app(smoke_test: bool = False) -> int:
    """Start embedded data bridge and open the standalone desktop app window."""
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), GeoHandler)
    port = httpd.server_address[1]
    url = f"http://127.0.0.1:{port}/"

    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()

    # Wait briefly for embedded bridge readiness
    for _ in range(20):
        try:
            with urllib.request.urlopen(f"{url}api/health", timeout=1.0) as resp:
                if resp.status == 200:
                    break
        except Exception:
            time.sleep(0.1)

    if smoke_test:
        with urllib.request.urlopen(f"{url}api/world-summary", timeout=2.0) as resp:
            print(f"Smoke test OK: port={port}, world-summary status={resp.status}")
        httpd.shutdown()
        httpd.server_close()
        return 0

    runtime = _find_app_runtime()
    if not runtime:
        _show_error_dialog(
            "SM01_Geographic",
            "Microsoft Edge 또는 Google Chrome 실행 파일을 찾을 수 없습니다.",
        )
        httpd.shutdown()
        httpd.server_close()
        return 1

    profile_dir = tempfile.mkdtemp(prefix="sm01_geo_app_")
    try:
        proc = subprocess.Popen(
            [
                runtime,
                f"--app={url}",
                "--window-size=1480,920",
                f"--user-data-dir={profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
            ],
            shell=False,
        )
        proc.wait()
    finally:
        httpd.shutdown()
        httpd.server_close()
        shutil.rmtree(profile_dir, ignore_errors=True)

    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="SM01_Geographic Standalone Desktop App")
    parser.add_argument("--smoke-test", action="store_true", help="Verify embedded bridge startup and exit")
    args = parser.parse_args()
    raise SystemExit(run_desktop_app(smoke_test=args.smoke_test))


if __name__ == "__main__":
    main()
