"""Map AWS resource IDs to Terraform addresses and find their blocks in .tf files."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

# Which state attribute holds the AWS-side ID we match findings on, per resource type.
ID_ATTRIBUTE = {
    "aws_instance": "id",
    "aws_ebs_volume": "id",
    "aws_eip": "allocation_id",
    "aws_lb": "arn",
    "aws_s3_bucket": "bucket",
    "aws_cloudwatch_log_group": "name",
    "aws_db_instance": "identifier",
    "aws_nat_gateway": "id",
}


@dataclass
class Block:
    path: Path
    resource_type: str
    name: str
    start: int   # offset of 'resource'
    end: int     # offset just after the closing brace

    @property
    def address(self) -> str:
        return f"{self.resource_type}.{self.name}"


def index_state(state_json: dict) -> dict[tuple[str, str], str]:
    """Return {(tf_type, aws_id): tf_address} from `terraform show -json` output."""
    index: dict[tuple[str, str], str] = {}

    def walk(module: dict) -> None:
        for r in module.get("resources", []):
            if r.get("mode", "managed") != "managed":
                continue
            attr = ID_ATTRIBUTE.get(r["type"], "id")
            value = (r.get("values") or {}).get(attr)
            if value:
                index[(r["type"], str(value))] = r["address"]
        for child in module.get("child_modules", []):
            walk(child)

    walk(state_json.get("values", {}).get("root_module", {}))
    return index


def load_state(path: str | Path | None) -> dict[tuple[str, str], str]:
    if not path:
        return {}
    return index_state(json.loads(Path(path).read_text()))


_BLOCK_START = re.compile(r'^resource\s+"([^"]+)"\s+"([^"]+)"\s*\{', re.M)


def find_blocks(tf_dir: str | Path) -> dict[str, Block]:
    """Find every top-level resource block in the .tf files of a directory."""
    blocks: dict[str, Block] = {}
    for path in sorted(Path(tf_dir).glob("*.tf")):
        text = path.read_text()
        for m in _BLOCK_START.finditer(text):
            end = _match_brace(text, m.end() - 1)
            b = Block(path, m.group(1), m.group(2), m.start(), end)
            blocks[b.address] = b
    return blocks


def _match_brace(text: str, open_at: int) -> int:
    """Return the offset just after the brace that closes text[open_at]. Skips strings and comments."""
    depth, i, n = 0, open_at, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            i += 1
            while i < n and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
        elif c == "#" or text.startswith("//", i):
            i = text.find("\n", i)
            if i == -1:
                break
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("Unbalanced braces in Terraform file")
