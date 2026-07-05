from tmlab.config import load_config
from tmlab.synth import run_synth
from tmlab.qc import run_qc
from tmlab.profiles import get_profile
from tmlab import io


def _prep(make_project, profile):
    paths = make_project(profile)
    cfg = load_config(paths["config"])
    run_synth(cfg, paths["data"])
    return cfg, io.read_all(paths["data"])


def test_biochemical_warn_and_reject(make_project):
    cfg, tables = _prep(make_project, "biochemical_assay")
    result = run_qc(tables, cfg, extra_rules=get_profile(cfg.profile).qc_rules())
    levels = [f["level"] for f in result["findings"]]
    assert "warn" in levels
    assert "reject" in levels
    assert "R4" in result["rejected_runs"]   # engineered 3SD control on R4


def test_qpcr_ntc_and_efficiency_rules(make_project):
    cfg, tables = _prep(make_project, "qpcr_validation")
    result = run_qc(tables, cfg, extra_rules=get_profile(cfg.profile).qc_rules())
    rules = {f["rule"] for f in result["findings"]}
    assert "ntc_negative" in rules       # accidentally-positive NTC on R2
    assert "efficiency" in rules
    # R2 is the out-of-spec plate (~85% efficiency) and positive NTC -> rejected
    assert "R2" in result["rejected_runs"]


def test_microbiology_controls_rule(make_project):
    cfg, tables = _prep(make_project, "microbiology_method_validation")
    result = run_qc(tables, cfg, extra_rules=get_profile(cfg.profile).qc_rules())
    rules = {f["rule"] for f in result["findings"]}
    assert "micro_controls" in rules
