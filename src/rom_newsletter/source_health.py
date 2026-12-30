"""Report discovery quality independently of newsletter publication."""

import json
import os
import sys
from datetime import date
from pathlib import Path
from statistics import median
from urllib.parse import urlparse


def assess(audit, history, today):
    lines = [
        "## Industry source health",
        "",
        "Source | Found | Dated | In window | Median | Latest | Status",
        "---|---:|---:|---:|---:|---|---",
    ]
    failed = False
    annotations = []
    for channel in ("newsroom", "rss"):
        report = audit.get(channel) or {}
        rows = dict(report.get("per_source", {}))
        errors = {e.get("id") or e.get("feed") for e in report.get("errors", [])}
        for key in errors:
            rows.setdefault(key, {})
        if not rows:
            failed = True
            annotations.append(("error", f"Missing {channel} metrics"))
        for key, row in sorted(rows.items()):
            name = urlparse(key).hostname or key
            found = row.get("listing_candidates", 0)
            dated = row.get("dated", 0)
            latest = row.get("latest")
            samples = history.setdefault(key, {})
            previous = [v for day, v in samples.items() if day < today.isoformat()]
            baseline = median(previous) if previous else None
            problems = []
            if key in errors:
                problems.append("fetch or parse error")
            if row.get("fallback"):
                problems.append(f"fallback ({row['fallback']})")
            if not found:
                problems.append("no candidates")
            elif dated * 2 <= found:
                problems.append("at least half undated")
            if baseline and found < baseline * 0.3:
                problems.append("over 70% below median")
            if problems:
                failed = True
                annotations.append(("error", f"{name} — {', '.join(problems)}"))
            else:
                samples[today.isoformat()] = found
                history[key] = dict(sorted(samples.items())[-8:])
            if latest and (today - date.fromisoformat(latest)).days > 90:
                problems.append("stale")
                annotations.append(("warning", f"{name} — no updates for over 90 days"))
            lines.append(
                f"{name} | {found} | {dated} | {row.get('in_window', 0)} | "
                f"{baseline or '—'} | {latest or '—'} | {', '.join(problems) or 'OK'}"
            )
    if not (audit.get("theme_filter") or {}).get("non_arxiv_kept"):
        annotations.append(("warning", "No industry stories passed the topic filter"))
    return failed, lines, annotations


def main():
    audit_path, history_path = map(Path, sys.argv[1:])
    history = json.loads(history_path.read_text()) if history_path.exists() else {}
    failed, lines, annotations = assess(
        json.loads(audit_path.read_text()), history, date.fromisoformat(os.environ["WEEK_END"])
    )
    summary = "\n".join(lines + [""] + [f"- {level} — {msg}" for level, msg in annotations])
    print(summary)
    for level, msg in annotations:
        print(f"::{level} title=Industry discovery::{msg}")
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
        print(summary, file=out)
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print(f"failed={str(failed).lower()}", file=out)
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        history_path.parent.mkdir(parents=True, exist_ok=True)
        history_path.write_text(json.dumps(history, indent=2))


if __name__ == "__main__":
    main()
