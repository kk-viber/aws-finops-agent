"""Compare this run with an earlier one: what's new, what got fixed, what's still open."""

from __future__ import annotations

import json
from pathlib import Path

from .models import Finding


def load(path: str | Path | None) -> list[dict] | None:
    return json.loads(Path(path).read_text()) if path else None


def compare(previous: list[dict], current: list[Finding]) -> dict:
    before = {f["id"]: f for f in previous}
    now = {f.id: f for f in current}
    new = [i for i in now if i not in before]
    resolved = [before[i] for i in before if i not in now]
    return {
        "new": new,
        "still_open": [i for i in now if i in before],
        "resolved": [{"id": r["id"], "title": r["title"], "resource_name": r["resource_name"],
                      "monthly_saving_usd": r.get("monthly_saving_usd")} for r in resolved],
        "saved_since_last_run": round(sum(r.get("monthly_saving_usd") or 0 for r in resolved), 2),
        "new_saving": round(sum(now[i].monthly_saving_usd or 0 for i in new), 2),
    }


def markdown(changes: dict) -> list[str]:
    lines = ["## Since the last run", "",
             f"- **New findings:** {len(changes['new'])} (about ${changes['new_saving']:,.2f}/month)",
             f"- **Fixed since then:** {len(changes['resolved'])} (about ${changes['saved_since_last_run']:,.2f}/month saved)",
             f"- **Still open:** {len(changes['still_open'])}", ""]
    for r in changes["resolved"]:
        lines.append(f"- Fixed: {r['title']}: {r['resource_name']}")
    return lines + [""]
