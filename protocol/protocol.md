---
title: "Placeholder assay validation protocol"
version: "0.1.0"
author: "Fabian Trigo, Beatriz Mena"
date: "2026-07-05"
---

# Protocol

> This is a human-authored, free-text protocol. The starter deliberately does
> **not** model protocol steps as structured data — that would be an ontology.
> Only the YAML front matter above is machine-read (for the report header).

## Objective

State the research question here. Example: *validate a candidate biochemical
assay against a reference method on synthetic serum samples.*

## Materials

- Instruments (see `metadata`-tracked `instruments.csv`)
- Reagent lots (see `reagent_lots.csv`)
- Controls (see `qc_runs.csv` and `project.yaml -> qc.controls`)

## Procedure

1. Prepare samples and record them in `samples.csv`.
2. Group measurements into runs in `runs.csv` (instrument + reagent lot + operator).
3. Record measurements in `measurements.csv` (tidy/long, one row per replicate).
4. Record control results in `qc_runs.csv`.
5. Log any excluded rows in `exclusions.csv` with a reason code.

## Acceptance criteria

Define per project. Defaults live in `project.yaml` (`qc`, `analytes[].valid_range`).
