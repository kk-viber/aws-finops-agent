"""Entry point for the browser version (Pyodide). Takes a snapshot JSON, returns the dashboard HTML.

The browser never talks to AWS. Make a snapshot with the command line
(finops-agent audit --live --save-snapshot) or edit the sample, then load it here.
"""

from __future__ import annotations

import json

from .agent.planner import rank_deterministic
from .checks import run_all
from .pricing import PriceBook
from .report import html
from .snapshot import Snapshot


def run_files(files: dict[str, list[list[str]]]) -> str:
    snaps = files.get("snapshot") or []
    if not snaps:
        raise ValueError("Add a snapshot JSON file.")
    snap = Snapshot.from_dict(json.loads(snaps[0][1]))
    prices = PriceBook()
    if files.get("prices"):
        merged = {k: dict(v) for k, v in prices.prices.items()}
        for group, values in json.loads(files["prices"][0][1]).items():
            merged.setdefault(group, {}).update(values)
        prices = PriceBook(merged)
    findings = rank_deterministic(run_all(snap, prices))
    return html.render(html.build_data(snap, findings, [], [], None, None))
