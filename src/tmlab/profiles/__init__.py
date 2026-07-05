"""Profile registry — a plain dict lookup, deliberately not a plugin system.

To add a project type: add a module here and register it below. To specialize
for a real project: copy the nearest profile directory and edit it.
"""
from __future__ import annotations

from importlib import import_module
from pathlib import Path

import yaml

_PROFILE_MODULES = {
    "biochemical_assay": "tmlab.profiles.biochemical_assay",
    "qpcr_validation": "tmlab.profiles.qpcr_validation",
    "microbiology_method_validation": "tmlab.profiles.microbiology_method_validation",
    "aquaculture_biomarkers": "tmlab.profiles.aquaculture_biomarkers",
}

PROFILES = tuple(_PROFILE_MODULES)


def get_profile(name: str):
    if name not in _PROFILE_MODULES:
        raise KeyError(f"Unknown profile '{name}'. Known: {', '.join(PROFILES)}.")
    return import_module(_PROFILE_MODULES[name])


def load_defaults(name: str) -> dict:
    """Read a profile's defaults.yaml (analytes, units, plot list, etc.)."""
    path = Path(__file__).parent / name / "defaults.yaml"
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text()) or {}
