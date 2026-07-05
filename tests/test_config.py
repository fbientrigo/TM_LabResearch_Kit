import pytest
import yaml

from tmlab.config import ConfigError, load_config


def _write(tmp_path, data: dict):
    p = tmp_path / "project.yaml"
    p.write_text(yaml.safe_dump(data))
    return str(p)


def _base():
    return {
        "project": {"name": "n", "short_id": "s"},
        "profile": "biochemical_assay",
        "data_flags": {"human_data": False},
        "analysis": {"seed": 1},
        "analytes": [{"name": "glucose", "unit": "mg/dL", "valid_range": [10, 800]}],
        "qc": {"controls": []},
        "report": {"title": "t", "author": "a", "include_sections": []},
    }


def test_loads_valid(tmp_path):
    cfg = load_config(_write(tmp_path, _base()))
    assert cfg.profile == "biochemical_assay"
    assert cfg.seed == 1
    assert cfg.expected_units["glucose"] == "mg/dL"


def test_unknown_profile_fails(tmp_path):
    d = _base(); d["profile"] = "not_a_profile"
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, d))


def test_human_data_true_hard_fails(tmp_path):
    d = _base(); d["data_flags"]["human_data"] = True
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, d))


def test_missing_identity_fails(tmp_path):
    d = _base(); d["project"] = {"name": "n"}   # no short_id
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, d))


def test_negative_sd_fails(tmp_path):
    d = _base()
    d["qc"]["controls"] = [{"control_name": "L1", "analyte": "glucose",
                            "expected_mean": 100, "expected_sd": -1}]
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, d))
