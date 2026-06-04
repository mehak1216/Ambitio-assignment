from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List


def evaluate_markdown(markdown: str) -> Dict[str, object]:
    citations = re.findall(r"\[[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+\]", markdown)
    bullets = [line for line in markdown.splitlines() if line.strip().startswith("- ")]
    cited_bullets = [line for line in bullets if re.search(r"\[[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+\]", line)]
    return {
        "bullet_count": len(bullets),
        "citation_count": len(citations),
        "citation_coverage": round(len(cited_bullets) / max(len(bullets), 1), 3),
        "has_evidence_log": "## Evidence log" in markdown,
        "has_open_questions": "## Open questions" in markdown,
    }


def build_demo_evaluation(baseline_path: Path, improved_path: Path, report_path: Path) -> Dict[str, object]:
    baseline = baseline_path.read_text(encoding="utf-8")
    improved = improved_path.read_text(encoding="utf-8")
    report = {
        "baseline": evaluate_markdown(baseline),
        "improved": evaluate_markdown(improved),
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report

