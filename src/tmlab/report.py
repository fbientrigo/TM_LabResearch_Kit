"""Render the markdown report from pipeline artifacts + config.

Everything but the 'results' section comes from artifacts; results comes from the
profile's analyze() output. Works on synthetic data before real data exists.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import polars as pl
from jinja2 import Environment, FileSystemLoader, select_autoescape

from .config import Config
from . import io

_TEMPLATE_DIR = "reports"
_TEMPLATE = "template.md.j2"

_NEXT_HINT = {
    "biochemical_assay": "assess linearity range and recovery on real calibrators.",
    "qpcr_validation": "confirm efficiency and LoD across independent runs.",
    "microbiology_method_validation": "expand discordant-sample resolution testing.",
    "aquaculture_biomarkers": "add a second timepoint to test biomarker dynamics.",
}


def render_report(config: Config, data_dir: str | Path, out_dir: str | Path,
                  synthetic: bool = True) -> Path:
    out_dir = Path(out_dir)
    validation = io.read_json(out_dir, "validation.json")
    qc = io.read_json(out_dir, "qc.json")
    results = io.read_json(out_dir, "results.json")

    exclusions = io.read_table(data_dir, "exclusions")
    exclusion_rows = exclusions.to_dicts() if exclusions.height else []

    # figures = profile figures + any QC Levey-Jennings charts on disk
    figures = list(results.get("figures", []))
    fig_dir = out_dir / "figures"
    if fig_dir.exists():
        for p in sorted(fig_dir.glob("lj_*.png")):
            rel = str(p)
            if rel not in figures:
                figures.append(rel)
    # make figure paths relative to the report location (out_dir)
    figures = [_relative(f, out_dir) for f in figures]

    env = Environment(
        loader=FileSystemLoader(_TEMPLATE_DIR),
        autoescape=select_autoescape(enabled_extensions=()),
        trim_blocks=True, lstrip_blocks=True,
    )
    template = env.get_template(_TEMPLATE)
    text = template.render(
        report=config.report,
        config=config,
        sections=set(config.report.include_sections),
        generated=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        row_counts=validation.get("row_counts", {}),
        analyte_names=config.analyte_names,
        validation=validation,
        qc=qc,
        results=results,
        exclusions=exclusion_rows,
        figures=figures,
        synthetic=synthetic,
        next_hint=_NEXT_HINT.get(config.profile, "define the next step."),
    )
    out = out_dir / "report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    return out


def _relative(path: str, base: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(Path(base).resolve()))
    except ValueError:
        return path
