"""I/O and formatting helpers for M03_Strategy scripts."""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

DEFAULT_REPORTS_DIR = Path(__file__).resolve().parents[2] / "reports"


def load_json_or_default(path: str | None, default_data: dict[str, Any]) -> dict[str, Any]:
    """Load JSON input from file if provided, otherwise return deep-ish copy of default."""
    if not path:
        return json.loads(json.dumps(default_data))
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Input file not found: {p}")
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def format_report(title: str, payload: dict[str, Any], output_format: str = "table") -> str:
    """Render strategy results as JSON or a clean human-readable text report."""
    if output_format == "json":
        return json.dumps(payload, ensure_ascii=False, indent=2)

    lines = [f"=== {title} ==="]
    for key, val in payload.items():
        if isinstance(val, list):
            lines.append(f"\n[{key}] ({len(val)} items)")
            for item in val:
                if isinstance(item, dict):
                    summary = " | ".join(f"{k}={v}" for k, v in item.items())
                    lines.append(f"  - {summary}")
                else:
                    lines.append(f"  - {item}")
        elif isinstance(val, dict):
            lines.append(f"\n[{key}]")
            for k, v in val.items():
                lines.append(f"  {k}: {v}")
        else:
            lines.append(f"{key}: {val}")
    return "\n".join(lines)


def _render_md_section(key: str, val: Any, heading_level: int = 2) -> list[str]:
    """Render a nested dict/list payload into clean Markdown sections and tables."""
    lines: list[str] = [f"{'#' * heading_level} {key}", ""]
    if isinstance(val, dict):
        scalars = {k: v for k, v in val.items() if not isinstance(v, (dict, list))}
        if scalars:
            for k, v in scalars.items():
                lines.append(f"- **{k}**: `{v}`")
            lines.append("")
        for k, v in val.items():
            if isinstance(v, (dict, list)):
                lines.extend(_render_md_section(k, v, min(heading_level + 1, 4)))
    elif isinstance(val, list):
        if not val:
            lines.append("_No items._")
            lines.append("")
        elif all(isinstance(item, dict) for item in val):
            cols: list[str] = []
            for item in val:
                for k in item.keys():
                    if k not in cols:
                        cols.append(k)
            lines.append("| " + " | ".join(cols) + " |")
            lines.append("| " + " | ".join(["---"] * len(cols)) + " |")
            for item in val:
                row_cells = [str(item.get(c, "")).replace("|", "\\|") for c in cols]
                lines.append("| " + " | ".join(row_cells) + " |")
            lines.append("")
        else:
            for item in val:
                lines.append(f"- {item}")
            lines.append("")
    else:
        lines.append(f"- `{val}`")
        lines.append("")
    return lines


def write_strategy_report(
    strategy_name: str,
    payload: dict[str, Any],
    reports_dir: str | Path | None = None,
    source: str = "demo",
) -> Path:
    """Save a Markdown execution report into `reports/` and return its Path."""
    out_dir = Path(reports_dir) if reports_dir else DEFAULT_REPORTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    now = dt.datetime.now()
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", strategy_name).strip("_").lower() or "strategy"
    filename = f"{now.strftime('%Y%m%d_%H%M%S_%f')[:19]}_{slug}.md"
    out_path = out_dir / filename

    md_lines: list[str] = [
        f"# {strategy_name} Execution Report",
        "",
        f"- **Executed At**: `{now.isoformat(timespec='seconds')}`",
        f"- **Source**: `{source}`",
        "",
    ]
    for k, v in payload.items():
        md_lines.extend(_render_md_section(k, v, heading_level=2))

    md_lines.extend(
        [
            "---",
            "",
            "<details>",
            "<summary>Raw JSON Output</summary>",
            "",
            "```json",
            json.dumps(payload, ensure_ascii=False, indent=2),
            "```",
            "",
            "</details>",
            "",
        ]
    )
    out_path.write_text("\n".join(md_lines), encoding="utf-8")
    return out_path
