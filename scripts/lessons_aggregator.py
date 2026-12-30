"""Multi-module lessons-learned aggregator for recursive improvement across M04, M05, and M06."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

HARNESS_ROOT = Path(__file__).resolve().parent.parent


def _load_json_safe(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def aggregate_lessons(harness_root: Path | None = None) -> dict[str, Any]:
    """Collect recursive lessons from M04 (paper), M05 (live executor), and M06 (monitor & upgrades)."""
    root = harness_root or HARNESS_ROOT

    # 1. M04 PaperTrading recursive lessons & evaluations
    m04_reports_dir = root / "M04_PaperTrading" / "reports"
    m04_lesson_files = sorted(m04_reports_dir.glob("recursive_lessons_learned_*.md")) if m04_reports_dir.is_dir() else []
    m04_eval_files = sorted(m04_reports_dir.glob("strategy_evaluation_*.json")) if m04_reports_dir.is_dir() else []
    m04_latest_eval = _load_json_safe(m04_eval_files[-1], {}) if m04_eval_files else {}

    # 2. M05 InvestmentExecutor monthly lessons
    m05_lessons = _load_json_safe(root / "M05_InvestmentExecutor" / "state" / "executor_lessons.json", [])
    if not isinstance(m05_lessons, list):
        m05_lessons = []

    # 3. M06 Monitor lessons memory & upgrade proposals/changelog
    m06_lessons = _load_json_safe(root / "M06_Monitor" / "memory" / "lessons_learned.json", {})
    m06_proposals = _load_json_safe(root / "M06_Monitor" / "upgrades" / "proposals.json", {"proposals": []})
    m06_changelog = _load_json_safe(root / "M06_Monitor" / "upgrades" / "changelog.json", {"history": []})

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "sources": {
            "m04_paper_recursive": {
                "lesson_reports": [p.name for p in m04_lesson_files[-5:]],
                "latest_evaluation_file": m04_eval_files[-1].name if m04_eval_files else None,
                "evaluation_count": len(m04_latest_eval.get("evaluations", [])),
            },
            "m05_live_executor": {
                "months_recorded": len(m05_lessons),
                "latest_month": m05_lessons[-1] if m05_lessons else None,
            },
            "m06_monitor_recursive": {
                "gain_factors_count": len(m06_lessons.get("gain_factors", [])),
                "loss_factors_count": len(m06_lessons.get("loss_factors", [])),
                "conflict_resolutions_count": len(m06_lessons.get("conflict_resolutions", [])),
                "proposals_count": len(m06_proposals.get("proposals", [])),
                "applied_upgrades_count": sum(
                    1 for h in m06_changelog.get("history", []) if h.get("action") == "apply"
                ),
            },
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Aggregate multi-module lessons learned across M04/M05/M06.")
    parser.add_argument("--json", action="store_true", help="Print JSON output.")
    args = parser.parse_args()
    summary = aggregate_lessons()
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
