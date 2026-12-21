"""Build the GitHub Pages site into _site/: the web app, a sample run, sample files and the Python package.

Run from the repository root: python web/build.py
"""

from __future__ import annotations

import html
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"
CONF = json.loads((ROOT / "web" / "site.json").read_text())


def main() -> None:
    shutil.rmtree(SITE, ignore_errors=True)
    SITE.mkdir()
    for name in ("index.html", "app.js", "config.js", "app-config.js"):
        shutil.copy(ROOT / "web" / name, SITE / name)

    # A sample run, so the first view works with no files.
    out = ROOT / "out-pages"
    shutil.rmtree(out, ignore_errors=True)
    subprocess.run(CONF["sample_cmd"] + ["--out", str(out)], cwd=ROOT, check=True)
    (SITE / "sample").mkdir()
    shutil.copy(out / "dashboard.html", SITE / "sample" / "dashboard.html")
    shutil.rmtree(out)

    # Sample input files people can download and edit.
    samples = SITE / "samples"
    samples.mkdir()
    links = []
    for item in CONF["samples"]:
        src = ROOT / item["path"]
        if item.get("combine"):
            data = [json.loads(p.read_text()) for p in sorted(src.glob("*.json"))]
            (samples / item["name"]).write_text(json.dumps(data, indent=2))
        else:
            shutil.copy(src, samples / item["name"])
        links.append(f'<li><a href="{html.escape(item["name"])}" download>{html.escape(item["name"])}</a>: {html.escape(item["about"])}</li>')
    (samples / "index.html").write_text(
        "<!DOCTYPE html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
        "<title>Sample files</title><body style='font:16px/1.6 system-ui;margin:24px;max-width:70ch'>"
        "<h1>Sample files</h1><p>Made-up data. Download, edit and run them on the main page.</p><ul>"
        + "".join(links) + "</ul><p><a href='../#try'>Back to the tool</a></p></body>")

    # The real package, loaded into Pyodide in the browser.
    pkg = ROOT / "src" / CONF["package"]
    dest = SITE / "py"
    files = []
    for p in sorted(pkg.rglob("*")):
        if p.is_file() and p.suffix in (".py", ".html") and "__pycache__" not in p.parts:
            rel = p.relative_to(pkg.parent).as_posix()
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(p, dest / rel)
            files.append(rel)
    (dest / "manifest.json").write_text(json.dumps(files))
    (SITE / ".nojekyll").write_text("")
    print(f"Built {SITE} with {len(files)} package files")


if __name__ == "__main__":
    sys.exit(main())
