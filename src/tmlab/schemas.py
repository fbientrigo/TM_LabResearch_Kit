"""Single source of truth for the seven data contracts.

Every other module (validator, synthetic generator, data-dictionary generator)
reads these definitions. Nothing here knows about a specific analyte or unit —
those are project config. This module owns *structure*, not *science*.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Word-tokens whose presence in a column name is a hard failure: they could
# re-identify a human. This is the enforcement behind `human_data: false`.
# Matched against word tokens (column split on non-alphanumerics), NOT as raw
# substrings, so legitimate lab columns like `reagent_name`/`control_name` pass
# while `patient_name`/`nombre_paciente`/`rut` are caught. Bare "name" is
# deliberately excluded — it collides with benign `*_name` columns; a human name
# column in practice reads as `nombre`, `apellido`, `patient`, or `paciente`.
PII_DENYLIST: tuple[str, ...] = (
    "rut", "dni", "nombre", "apellido", "paciente", "patient", "dob",
    "birth", "birthdate", "mrn", "ficha", "email", "phone", "telefono",
    "address", "direccion", "passport", "ssn",
)


def pii_tokens(column: str) -> set[str]:
    """Word tokens of a column name for PII matching (split on non-alphanumerics)."""
    import re
    return {t for t in re.split(r"[^a-z0-9]+", column.lower()) if t}


@dataclass(frozen=True)
class Column:
    name: str
    dtype: str                       # "str" | "int" | "float" | "date"
    required: bool = True
    nullable: bool = False           # may the value be null when the column is present?
    fk: tuple[str, str] | None = None  # (table, column) referential target
    codelist: str | None = None      # key in metadata/codelists.yaml to check membership
    unique: bool = False
    doc: str = ""


@dataclass(frozen=True)
class Schema:
    name: str                        # logical table name, == csv stem
    columns: list[Column]
    # composite uniqueness (beyond single-column `unique`), e.g. dedup key
    unique_together: tuple[tuple[str, ...], ...] = field(default_factory=tuple)
    doc: str = ""

    @property
    def required_columns(self) -> list[str]:
        return [c.name for c in self.columns if c.required]

    def column(self, name: str) -> Column | None:
        return next((c for c in self.columns if c.name == name), None)


SAMPLES = Schema(
    name="samples",
    doc="One row per physical sample. Opaque IDs only; never a human identifier.",
    columns=[
        Column("sample_id", "str", unique=True, doc="Opaque project-assigned ID, e.g. S0001."),
        Column("sample_type", "str", codelist="sample_type", doc="From codelists.yaml."),
        Column("collected_date", "date", nullable=True, doc="ISO date; null allowed for synthetic."),
        Column("source_label", "str", doc="Opaque group/origin label, e.g. batchA, lakeX."),
        Column("matrix", "str", codelist="matrix", doc="Sample matrix, e.g. serum, water."),
        Column("species", "str", required=False, nullable=True),
        Column("tissue", "str", required=False, nullable=True),
        Column("storage_temp_c", "float", required=False, nullable=True),
        Column("notes", "str", required=False, nullable=True, doc="Free text; never PII."),
    ],
)

RUNS = Schema(
    name="runs",
    doc="One row per analytical run/batch. Groups measurements for QC.",
    columns=[
        Column("run_id", "str", unique=True, doc="Opaque ID, e.g. R2026-03."),
        Column("run_date", "date", doc="ISO date."),
        Column("instrument_id", "str", fk=("instruments", "instrument_id")),
        Column("operator_code", "str", doc="Opaque code, e.g. OP1. Never a real name."),
        Column("profile", "str", doc="Must match project.yaml profile."),
        Column("reagent_lot_id", "str", required=False, nullable=True,
               fk=("reagent_lots", "reagent_lot_id")),
        Column("batch_label", "str", required=False, nullable=True),
        Column("temperature_c", "float", required=False, nullable=True),
        Column("notes", "str", required=False, nullable=True),
    ],
)

MEASUREMENTS = Schema(
    name="measurements",
    doc="Tidy/long measurements. One row per (sample, run, analyte, replicate).",
    unique_together=(("sample_id", "run_id", "analyte", "replicate"),),
    columns=[
        Column("measurement_id", "str", unique=True),
        Column("sample_id", "str", fk=("samples", "sample_id")),
        Column("run_id", "str", fk=("runs", "run_id")),
        Column("analyte", "str", doc="Must be in project.yaml analytes."),
        Column("value", "float", nullable=True, doc="Null allowed only if `flag` explains why."),
        Column("unit", "str", codelist="unit", doc="Checked against analyte's expected unit."),
        Column("replicate", "int", doc="Replicate index >= 1."),
        # profile columns (optional, present depending on profile)
        Column("abs", "float", required=False, nullable=True, doc="Absorbance (biochemical)."),
        Column("ct", "float", required=False, nullable=True, doc="Cycle threshold (qPCR)."),
        Column("cfu_count", "float", required=False, nullable=True, doc="Colony count (micro)."),
        Column("concentration", "float", required=False, nullable=True),
        Column("flag", "str", required=False, nullable=True, doc="QC/quality note."),
        Column("raw_value", "float", required=False, nullable=True),
    ],
)

QC_RUNS = Schema(
    name="qc_runs",
    doc="Control-material results per run. Feeds the QC engine.",
    columns=[
        Column("qc_id", "str", unique=True),
        Column("run_id", "str", fk=("runs", "run_id")),
        Column("control_name", "str", doc="e.g. L1, L2, NTC, pos_ctrl."),
        Column("analyte", "str"),
        Column("value", "float", nullable=True),
        Column("unit", "str", codelist="unit"),
        Column("control_lot_id", "str", required=False, nullable=True,
               fk=("reagent_lots", "reagent_lot_id")),
        Column("expected_mean", "float", required=False, nullable=True,
               doc="Overrides project.yaml qc limits if present."),
        Column("expected_sd", "float", required=False, nullable=True),
        Column("replicate", "int", required=False, nullable=True),
    ],
)

EXCLUSIONS = Schema(
    name="exclusions",
    doc="Additive audit trail of dropped rows. Analysis filters these; never deletes.",
    columns=[
        Column("exclusion_id", "str", unique=True),
        Column("target_table", "str", doc="samples | measurements | runs."),
        Column("target_id", "str", doc="Must exist in target_table."),
        Column("reason_code", "str", codelist="exclusion_reason"),
        Column("excluded_by", "str", doc="Opaque code."),
        Column("excluded_date", "date"),
        Column("notes", "str", required=False, nullable=True),
    ],
)

INSTRUMENTS = Schema(
    name="instruments",
    doc="Instrument inventory for traceability.",
    columns=[
        Column("instrument_id", "str", unique=True),
        Column("instrument_type", "str", codelist="instrument_type"),
        Column("model_label", "str"),
        Column("serial_label", "str", required=False, nullable=True),
        Column("last_calibration_date", "date", required=False, nullable=True),
        Column("location_label", "str", required=False, nullable=True),
        Column("notes", "str", required=False, nullable=True),
    ],
)

REAGENT_LOTS = Schema(
    name="reagent_lots",
    doc="Reagent lot inventory. Lot-to-lot variation is a first-order QC concern.",
    columns=[
        Column("reagent_lot_id", "str", unique=True),
        Column("reagent_name", "str"),
        Column("lot_label", "str"),
        Column("expiry_date", "date", required=False, nullable=True),
        Column("received_date", "date", required=False, nullable=True),
        Column("vendor_label", "str", required=False, nullable=True),
        Column("notes", "str", required=False, nullable=True),
    ],
)

# Ordered so that referenced tables come before the tables that reference them.
ALL_SCHEMAS: list[Schema] = [
    INSTRUMENTS,
    REAGENT_LOTS,
    SAMPLES,
    RUNS,
    MEASUREMENTS,
    QC_RUNS,
    EXCLUSIONS,
]

SCHEMAS_BY_NAME: dict[str, Schema] = {s.name: s for s in ALL_SCHEMAS}
