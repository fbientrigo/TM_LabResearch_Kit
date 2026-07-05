from tmlab import datadict
from tmlab.schemas import ALL_SCHEMAS, SCHEMAS_BY_NAME, pii_tokens, PII_DENYLIST


def test_seven_contracts():
    assert len(ALL_SCHEMAS) == 7
    assert set(SCHEMAS_BY_NAME) == {
        "samples", "runs", "measurements", "qc_runs",
        "exclusions", "instruments", "reagent_lots",
    }


def test_every_schema_has_a_unique_id():
    for s in ALL_SCHEMAS:
        assert any(c.unique for c in s.columns), s.name


def test_fk_targets_exist():
    for s in ALL_SCHEMAS:
        for c in s.columns:
            if c.fk:
                target, col = c.fk
                assert target in SCHEMAS_BY_NAME
                assert SCHEMAS_BY_NAME[target].column(col) is not None


def test_pii_tokens_word_boundary():
    # benign lab columns must NOT be flagged
    for benign in ("reagent_name", "control_name", "model_label", "vendor_label"):
        assert not (pii_tokens(benign) & set(PII_DENYLIST)), benign
    # human identifiers MUST be flagged
    for bad in ("nombre", "patient_id", "rut", "nombre_paciente", "email"):
        assert pii_tokens(bad) & set(PII_DENYLIST), bad


def test_datadict_render_is_deterministic():
    assert datadict.render() == datadict.render()
    assert "data_dictionary" not in datadict.render()  # sanity: it's a doc, renders tables
    assert "| column |" in datadict.render()
