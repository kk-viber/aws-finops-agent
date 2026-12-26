"""Entry point for the browser version (Pyodide). Takes a snapshot JSON, returns the dashboard HTML.

The browser never talks to AWS. Make a snapshot with the command line
(finops-agent audit --live --save-snapshot) or edit the sample, then load it here.
"""

from __future__ import annotations

import json

from .agent.planner import rank_deterministic
from .checks import run_regions
from .pricing import PriceBook
from .report import html
from .snapshot import Snapshot


def run_files(files: dict[str, list[list[str]]]) -> str:
    snaps = files.get("snapshot") or []
    if not snaps:
        raise ValueError("Add a snapshot JSON file.")
    regions = [Snapshot.from_dict(json.loads(text)) for _name, text in snaps]
    snap = regions[0] if len(regions) == 1 else Snapshot(**{**regions[0].__dict__, "region": ", ".join(r.region for r in regions)})
    prices = PriceBook()
    if files.get("prices"):
        merged = {k: dict(v) for k, v in prices.prices.items()}
        for group, values in json.loads(files["prices"][0][1]).items():
            merged.setdefault(group, {}).update(values)
        prices = PriceBook(merged)
    findings = rank_deterministic(run_regions(regions, prices))
    return html.render(html.build_data(snap, findings, [], [], None, None))
