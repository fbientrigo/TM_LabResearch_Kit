"""tmlab command-line interface (stdlib argparse — no third-party CLI dep).

Subcommands map 1:1 to Makefile targets. Every command is file-in/file-out.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import io
from .config import ConfigError, load_config


def _common(p: argparse.ArgumentParser):
    p.add_argument("--config", default="project.yaml")
    p.add_argument("--data", default="data/synthetic")
    p.add_argument("--out", default="reports/out")


def cmd_synthetic(args) -> int:
    from .synth import run_synth
    config = load_config(args.config)
    tables = run_synth(config, args.data)
    print(f"synthetic: wrote {len(tables)} tables to {args.data} (seed={config.seed})")
    return 0


def cmd_validate(args) -> int:
    from .validate import validate
    config = load_config(args.config)
    tables = io.read_all(args.data)
    result = validate(tables, config)
    io.write_json(result, args.out, "validation.json")
    print(f"validate: {'PASS' if result['ok'] else 'FAIL'} "
          f"({result['n_errors']} errors, {result['n_warnings']} warnings)")
    return 0 if result["ok"] else 1


def cmd_qc(args) -> int:
    from .qc import run_qc, levey_jennings_figures
    from .profiles import get_profile
    config = load_config(args.config)
    tables = io.read_all(args.data)
    profile = get_profile(config.profile)
    result = run_qc(tables, config, extra_rules=profile.qc_rules())
    io.write_json(result, args.out, "qc.json")
    figs = levey_jennings_figures(tables, config, Path(args.out) / "figures")
    print(f"qc: {result['n_findings']} findings "
          f"({result['n_reject']} reject, {result['n_warn']} warn); "
          f"{len(figs)} LJ chart(s); rejected runs: {result['rejected_runs'] or 'none'}")
    return 0


def cmd_analyze(args) -> int:
    from .profiles import get_profile
    config = load_config(args.config)
    tables = io.read_all(args.data)
    profile = get_profile(config.profile)
    result = profile.analyze(tables, config)
    io.write_json(result.to_dict(), args.out, "results.json")
    print(f"analyze: wrote results.json ({len(result.figures)} figure(s))")
    return 0


def cmd_report(args) -> int:
    from .report import render_report
    config = load_config(args.config)
    synthetic = Path(args.data).resolve().name == "synthetic"
    out = render_report(config, args.data, args.out, synthetic=synthetic)
    print(f"report: wrote {out}")
    return 0


def cmd_datadict(args) -> int:
    from .datadict import write
    path = write()
    print(f"datadict: wrote {path}")
    return 0


def cmd_all(args) -> int:
    for fn in (cmd_synthetic, cmd_validate, cmd_qc, cmd_analyze, cmd_report):
        rc = fn(args)
        if rc != 0 and fn is cmd_validate:
            print("all: stopping — validation failed.", file=sys.stderr)
            return rc
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tmlab", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, fn, help_ in [
        ("synthetic", cmd_synthetic, "generate seeded synthetic data"),
        ("validate", cmd_validate, "run schema/referential/PII checks"),
        ("qc", cmd_qc, "run QC engine + Levey-Jennings"),
        ("analyze", cmd_analyze, "run profile statistics"),
        ("report", cmd_report, "render markdown report"),
        ("all", cmd_all, "run the full pipeline"),
        ("datadict", cmd_datadict, "regenerate metadata/data_dictionary.md"),
    ]:
        p = sub.add_parser(name, help=help_)
        _common(p)
        p.set_defaults(func=fn)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ConfigError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
