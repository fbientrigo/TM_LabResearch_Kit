"""Generate metadata/data_dictionary.md from schemas.py so it can never drift
from the contracts. Do not hand-edit the output.
"""
from __future__ import annotations

from pathlib import Path

from .schemas import ALL_SCHEMAS, PII_DENYLIST


def render() -> str:
    lines = [
        "# Data dictionary",
        "",
        "> Generated from `src/tmlab/schemas.py`. Do not edit by hand; run "
        "`tmlab datadict` to regenerate.",
        "",
        "**Never included in any table** (hard-failed by the validator): "
        + ", ".join(f"`{t}`" for t in PII_DENYLIST) + ".",
        "",
    ]
    for s in ALL_SCHEMAS:
        lines.append(f"## `{s.name}.csv`")
        lines.append("")
        if s.doc:
            lines.append(s.doc)
            lines.append("")
        lines.append("| column | type | required | nullable | fk | codelist | unique | notes |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for c in s.columns:
            fk = f"{c.fk[0]}.{c.fk[1]}" if c.fk else ""
            lines.append(
                f"| `{c.name}` | {c.dtype} | {'yes' if c.required else 'no'} | "
                f"{'yes' if c.nullable else 'no'} | {fk} | {c.codelist or ''} | "
                f"{'yes' if c.unique else ''} | {c.doc} |"
            )
        if s.unique_together:
            combos = "; ".join("(" + ", ".join(cc) + ")" for cc in s.unique_together)
            lines.append("")
            lines.append(f"Composite unique (surfaced as warning): {combos}.")
        lines.append("")
    return "\n".join(lines)


def write(path: str | Path = "metadata/data_dictionary.md") -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render())
    return path
