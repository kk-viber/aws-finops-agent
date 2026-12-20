"""Turn findings into the smallest possible Terraform edits."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..models import Finding, FixKind
from .locate import Block, find_blocks


@dataclass
class Change:
    finding: Finding
    address: str | None
    path: Path | None
    applied: bool
    note: str = ""


@dataclass
class PatchSet:
    """Edited file contents for one pull request."""

    files: dict[Path, str] = field(default_factory=dict)       # path -> new content
    originals: dict[Path, str] = field(default_factory=dict)   # path -> original content
    changes: list[Change] = field(default_factory=list)

    def current(self, path: Path) -> str:
        if path not in self.files:
            self.originals[path] = path.read_text()
            self.files[path] = self.originals[path]
        return self.files[path]

    def diff(self, root: Path) -> str:
        out = []
        for path, new in self.files.items():
            old = self.originals[path]
            if old == new:
                continue
            rel = path.relative_to(root) if path.is_relative_to(root) else path
            out.extend(difflib.unified_diff(
                old.splitlines(keepends=True), new.splitlines(keepends=True),
                fromfile=f"a/{rel}", tofile=f"b/{rel}",
            ))
        return "".join(out)

    @property
    def has_edits(self) -> bool:
        return any(self.originals[p] != c for p, c in self.files.items())


def _fmt_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return f'"{v}"'


def _block_text(text: str, b: Block) -> str:
    return text[b.start:b.end]


def set_attribute(block_text: str, attribute: str, value) -> str:
    """Set a top-level attribute in a resource block, adding it if missing."""
    rendered = _fmt_value(value)
    pattern = re.compile(rf"^(\s*){re.escape(attribute)}(\s*)=\s*[^\n#]+", re.M)
    if pattern.search(block_text):
        return pattern.sub(lambda m: f"{m.group(1)}{attribute}{m.group(2)}= {rendered}", block_text, count=1)
    # Add before the closing brace, using the indentation of the first attribute.
    indent = re.search(r"\{\n(\s+)\S", block_text)
    pad = indent.group(1) if indent else "  "
    body, closing = block_text[: block_text.rstrip().rfind("}")], "}"
    return f"{body.rstrip()}\n{pad}{attribute} = {rendered}\n{closing}"


def apply_fixes(findings: list[Finding], tf_dir: str | Path, state_index: dict[tuple[str, str], str]) -> PatchSet:
    """Apply a group of fixes and return the edited files. Nothing is written to disk."""
    tf_dir = Path(tf_dir)
    blocks = find_blocks(tf_dir)
    ps = PatchSet()
    for f in findings:
        fix = f.fix
        if fix.kind == FixKind.REPORT_ONLY:
            ps.changes.append(Change(f, None, None, False, "report only"))
            continue
        # S3 lifecycle fixes key off the bucket; everything else off its own resource.
        lookup_type = fix.resource_type
        address = state_index.get((lookup_type, f.resource_id))
        block = blocks.get(address) if address else None
        if block is None:
            ps.changes.append(Change(f, address, None, False,
                                     "not managed by Terraform here: add an import block or fix by hand"))
            continue
        text = ps.current(block.path)
        # Re-find the block in the edited text: earlier edits may have moved offsets.
        current_block = _refind(text, block)
        old = _block_text(text, current_block)
        if fix.kind == FixKind.MODIFY or (fix.kind == FixKind.ADD and fix.attribute):
            new = set_attribute(old, fix.attribute, fix.new_value)
            text = text[:current_block.start] + new + text[current_block.end:]
        elif fix.kind == FixKind.ADD and fix.extra_hcl:
            text = text.rstrip() + "\n\n" + fix.extra_hcl
        elif fix.kind == FixKind.DELETE:
            end = current_block.end
            while end < len(text) and text[end] == "\n":
                end += 1
            text = text[:current_block.start] + text[end:]
        ps.files[block.path] = text
        ps.changes.append(Change(f, address, block.path, True))
    return ps


def _refind(text: str, block: Block) -> Block:
    from .locate import _match_brace

    m = re.search(rf'^resource\s+"{re.escape(block.resource_type)}"\s+"{re.escape(block.name)}"\s*\{{', text, re.M)
    if not m:
        raise ValueError(f"Block {block.address} disappeared during patching")
    return Block(block.path, block.resource_type, block.name, m.start(), _match_brace(text, m.end() - 1))
