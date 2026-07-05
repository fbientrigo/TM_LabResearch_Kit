# tm-lab-research-starter — thin wrapper over the `tmlab` CLI.
# All targets are file-in / file-out and run offline on synthetic data.

CONFIG ?= project.yaml
DATA   ?= data/synthetic
OUT    ?= reports/out

.PHONY: help all synthetic validate qc analyze report test clean

help:
	@echo "Targets:"
	@echo "  make synthetic  - generate seeded synthetic data into $(DATA)"
	@echo "  make validate   - schema/referential/PII checks -> $(OUT)/validation.json"
	@echo "  make qc         - QC engine + Levey-Jennings -> $(OUT)/qc.json"
	@echo "  make analyze    - profile statistics -> $(OUT)/results.json"
	@echo "  make report     - render markdown report -> $(OUT)/report.md"
	@echo "  make all        - run the full pipeline in order"
	@echo "  make test       - run the test suite"
	@echo "  make clean      - remove generated outputs"
	@echo ""
	@echo "Override: CONFIG=... DATA=... OUT=..."

synthetic:
	tmlab synthetic --config $(CONFIG) --data $(DATA)

validate:
	tmlab validate --config $(CONFIG) --data $(DATA) --out $(OUT)

qc:
	tmlab qc --config $(CONFIG) --data $(DATA) --out $(OUT)

analyze:
	tmlab analyze --config $(CONFIG) --data $(DATA) --out $(OUT)

report:
	tmlab report --config $(CONFIG) --data $(DATA) --out $(OUT)

all: synthetic validate qc analyze report

test:
	pytest -q

clean:
	rm -rf $(OUT)/*.json $(OUT)/*.md $(OUT)/figures/*.png
