"""End-to-end: synthetic -> validate -> qc -> analyze -> report, per profile."""
import json
from pathlib import Path

import pytest

from tmlab.cli import main

PROFILES = [
    "biochemical_assay",
    "qpcr_validation",
    "microbiology_method_validation",
    "aquaculture_biomarkers",
]


def _run(cmd, paths):
    return main([cmd, "--config", paths["config"],
                 "--data", paths["data"], "--out", paths["out"]])


@pytest.mark.parametrize("profile", PROFILES)
def test_full_pipeline(make_project, profile):
    paths = make_project(profile)
    assert _run("synthetic", paths) == 0
    assert _run("validate", paths) == 0        # synthetic passes (warnings only)
    assert _run("qc", paths) == 0
    assert _run("analyze", paths) == 0
    assert _run("report", paths) == 0

    out = Path(paths["out"])
    for artifact in ("validation.json", "qc.json", "results.json", "report.md"):
        assert (out / artifact).exists(), artifact

    validation = json.loads((out / "validation.json").read_text())
    assert validation["ok"] is True

    report = (out / "report.md").read_text()
    assert "## Exclusions" in report
    assert "SYNTHETIC" in report            # limitation banner on synthetic data


def test_all_command(make_project):
    paths = make_project("biochemical_assay")
    assert _run("all", paths) == 0
    assert (Path(paths["out"]) / "report.md").exists()
