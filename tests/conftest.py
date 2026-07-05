"""Shared test fixtures. Tests run fully offline on synthetic data."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tmlab.profiles import load_defaults

REPO_ROOT = Path(__file__).resolve().parents[1]


def _config_dict(profile: str) -> dict:
    """Minimal, valid project.yaml content for a given profile, using the
    profile's own analyte defaults."""
    defaults = load_defaults(profile)
    analytes = defaults.get("analytes", [{"name": "x", "unit": "AU"}])
    # controls only where the profile ships quantitative L1/L2 (biochemical);
    # others rely on profile QC rules / row-level limits, so leave empty.
    controls = []
    if profile == "biochemical_assay":
        controls = [
            {"control_name": "L1", "analyte": "glucose",
             "expected_mean": 100.0, "expected_sd": 4.0},
            {"control_name": "L2", "analyte": "glucose",
             "expected_mean": 300.0, "expected_sd": 9.0},
        ]
    return {
        "project": {"name": f"{profile} test", "short_id": profile,
                    "description": "test", "sponsor": "TBD", "version": "0.1.0"},
        "profile": profile,
        "sample_type": "synthetic",
        "data_flags": {"human_data": False, "animal_data": False, "pathogen_data": False},
        "analysis": {"seed": 7},
        "analytes": analytes,
        "qc": {"controls": controls, "warn_k": 2.0, "reject_k": 3.0},
        "report": {"title": "t", "author": "t",
                   "include_sections": ["dataset_summary", "qc_summary",
                                        "exclusions", "results", "limitations"]},
        "extensions": {},
    }


@pytest.fixture
def make_project(tmp_path):
    """Factory: writes a project.yaml + codelists into a temp dir, returns paths."""
    def _make(profile: str = "biochemical_assay"):
        cfg_path = tmp_path / "project.yaml"
        cfg_path.write_text(yaml.safe_dump(_config_dict(profile)))
        # copy codelists so validator can resolve them
        meta = tmp_path / "metadata"
        meta.mkdir(exist_ok=True)
        (meta / "codelists.yaml").write_text(
            (REPO_ROOT / "metadata" / "codelists.yaml").read_text())
        # copy report template so render_report can find it under cwd
        reports = tmp_path / "reports"
        reports.mkdir(exist_ok=True)
        (reports / "template.md.j2").write_text(
            (REPO_ROOT / "reports" / "template.md.j2").read_text())
        data_dir = tmp_path / "data" / "synthetic"
        out_dir = tmp_path / "reports" / "out"
        return {"config": str(cfg_path), "data": str(data_dir),
                "out": str(out_dir), "root": tmp_path}
    return _make


@pytest.fixture(autouse=True)
def _chdir(tmp_path, monkeypatch):
    # validator/report read relative paths (metadata/, reports/); run in tmp_path
    monkeypatch.chdir(tmp_path)
    yield
