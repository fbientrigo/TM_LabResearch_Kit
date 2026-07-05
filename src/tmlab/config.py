"""Load and validate project.yaml into a typed object.

Fails loudly on: unknown profile, missing required identity fields, and
human_data == true (the enforced scope guard).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


class ConfigError(ValueError):
    """Raised when project.yaml is malformed or violates a hard constraint."""


@dataclass(frozen=True)
class Analyte:
    name: str
    unit: str
    valid_range: tuple[float, float] | None = None


@dataclass(frozen=True)
class Control:
    control_name: str
    analyte: str
    expected_mean: float
    expected_sd: float


@dataclass(frozen=True)
class QCConfig:
    controls: list[Control]
    warn_k: float = 2.0
    reject_k: float = 3.0


@dataclass(frozen=True)
class ReportConfig:
    title: str
    author: str
    include_sections: list[str]


@dataclass(frozen=True)
class Config:
    name: str
    short_id: str
    description: str
    sponsor: str
    version: str
    profile: str
    sample_type: str
    human_data: bool
    animal_data: bool
    pathogen_data: bool
    seed: int
    analytes: list[Analyte]
    qc: QCConfig
    report: ReportConfig
    extensions: dict = field(default_factory=dict)

    def analyte(self, name: str) -> Analyte | None:
        return next((a for a in self.analytes if a.name == name), None)

    @property
    def analyte_names(self) -> list[str]:
        return [a.name for a in self.analytes]

    @property
    def expected_units(self) -> dict[str, str]:
        return {a.name: a.unit for a in self.analytes}


# Kept in sync with profiles/__init__.py PROFILES; duplicated here so config can
# validate the name without importing profile code (keeps core decoupled).
KNOWN_PROFILES = (
    "biochemical_assay",
    "qpcr_validation",
    "microbiology_method_validation",
    "aquaculture_biomarkers",
)


def _require(d: dict, key: str, ctx: str):
    if key not in d or d[key] in (None, ""):
        raise ConfigError(f"Missing required field '{key}' in {ctx}.")
    return d[key]


def load_config(path: str | Path = "project.yaml") -> Config:
    raw = yaml.safe_load(Path(path).read_text())
    if not isinstance(raw, dict):
        raise ConfigError(f"{path} did not parse to a mapping.")

    proj = raw.get("project") or {}
    profile = _require(raw, "profile", "project.yaml")
    if profile not in KNOWN_PROFILES:
        raise ConfigError(
            f"Unknown profile '{profile}'. Known: {', '.join(KNOWN_PROFILES)}."
        )

    flags = raw.get("data_flags") or {}
    human = bool(flags.get("human_data", False))
    if human:
        raise ConfigError(
            "human_data is true. Human/patient data is out of scope for this "
            "starter; the pipeline is hard-stopped to prevent clinical/PII scope creep."
        )

    analytes_raw = raw.get("analytes") or []
    analytes = [
        Analyte(
            name=_require(a, "name", "analytes[]"),
            unit=_require(a, "unit", "analytes[]"),
            valid_range=(tuple(a["valid_range"]) if a.get("valid_range") else None),
        )
        for a in analytes_raw
    ]

    qc_raw = raw.get("qc") or {}
    controls = [
        Control(
            control_name=_require(c, "control_name", "qc.controls[]"),
            analyte=_require(c, "analyte", "qc.controls[]"),
            expected_mean=float(_require(c, "expected_mean", "qc.controls[]")),
            expected_sd=float(_require(c, "expected_sd", "qc.controls[]")),
        )
        for c in (qc_raw.get("controls") or [])
    ]
    for c in controls:
        if c.expected_sd <= 0:
            raise ConfigError(f"Control {c.control_name}/{c.analyte} has SD <= 0.")
    qc = QCConfig(
        controls=controls,
        warn_k=float(qc_raw.get("warn_k", 2.0)),
        reject_k=float(qc_raw.get("reject_k", 3.0)),
    )

    rep_raw = raw.get("report") or {}
    report = ReportConfig(
        title=rep_raw.get("title", proj.get("name", "Report")),
        author=rep_raw.get("author", ""),
        include_sections=list(rep_raw.get("include_sections") or []),
    )

    analysis = raw.get("analysis") or {}

    return Config(
        name=_require(proj, "name", "project"),
        short_id=_require(proj, "short_id", "project"),
        description=proj.get("description", ""),
        sponsor=proj.get("sponsor", "TBD"),
        version=str(proj.get("version", "0.0.0")),
        profile=profile,
        sample_type=raw.get("sample_type", "unknown"),
        human_data=human,
        animal_data=bool(flags.get("animal_data", False)),
        pathogen_data=bool(flags.get("pathogen_data", False)),
        seed=int(analysis.get("seed", 0)),
        analytes=analytes,
        qc=qc,
        report=report,
        extensions=raw.get("extensions") or {},
    )
