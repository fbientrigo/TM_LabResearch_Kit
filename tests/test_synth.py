import polars as pl

from tmlab.config import load_config
from tmlab.synth import run_synth
from tmlab import io


def _gen(make_project, profile):
    paths = make_project(profile)
    cfg = load_config(paths["config"])
    run_synth(cfg, paths["data"])
    return paths, io.read_all(paths["data"])


def test_all_seven_tables_written(make_project):
    _, tables = _gen(make_project, "biochemical_assay")
    assert set(tables) == {"samples", "runs", "measurements", "qc_runs",
                           "exclusions", "instruments", "reagent_lots"}
    assert tables["measurements"].height > 0


def test_defect_fixtures_present(make_project):
    _, tables = _gen(make_project, "biochemical_assay")
    m = tables["measurements"]
    # missing value with explanatory flag
    null_vals = m.filter(pl.col("value").is_null())
    assert null_vals.height >= 1
    assert null_vals.filter(pl.col("flag").is_not_null()).height >= 1
    # unit error present
    assert m.filter(pl.col("unit") == "g/L").height >= 1
    # duplicate composite key present
    dup = m.select(["sample_id", "run_id", "analyte", "replicate"]).is_duplicated()
    assert int(dup.sum()) >= 1
    # exclusions non-empty
    assert tables["exclusions"].height >= 1


def test_determinism(make_project):
    paths = make_project("biochemical_assay")
    cfg = load_config(paths["config"])
    run_synth(cfg, paths["data"])
    first = io.read_table(paths["data"], "measurements")
    run_synth(cfg, paths["data"])
    second = io.read_table(paths["data"], "measurements")
    assert first.equals(second)


def test_no_pii_columns_in_any_profile(make_project):
    from tmlab.schemas import pii_tokens, PII_DENYLIST
    for profile in ("biochemical_assay", "qpcr_validation",
                    "microbiology_method_validation", "aquaculture_biomarkers"):
        _, tables = _gen(make_project, profile)
        for name, df in tables.items():
            for col in df.columns:
                assert not (pii_tokens(col) & set(PII_DENYLIST)), (profile, name, col)
