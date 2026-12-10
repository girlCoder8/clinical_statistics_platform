# Clinical Statistics Platform — common tasks
.PHONY: help install install-r db run-py run-r qc review clinical tlf pipeline test test-py test-r lint clean

SAP ?= config/sap/STUDY-001.yaml
DB  ?= data/reporting/STUDY-001.sqlite

help:            ## Show targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

install:         ## Install Python package + dev tools
	pip install -e ".[dev]"

install-r:       ## Install the R QC package
	R CMD INSTALL R/cspR

db:              ## SDTM -> ADaM -> validated reporting DB
	csp build-db --db $(DB)

run-py:          ## Execute SAP (Python production)
	csp run-sap --sap $(SAP) --db $(DB) --out outputs/python

run-r:           ## Execute SAP (independent R QC)
	Rscript R/cspR/inst/scripts/run_sap.R --sap $(SAP) --db $(DB) --out outputs/r

qc:              ## Double-programming comparison
	csp qc-compare --sap $(SAP) --primary outputs/python/results.csv --qc outputs/r/results.csv

review:          ## Peer-review package
	csp review --sap $(SAP) --db $(DB)

clinical:        ## Disease-state plausibility checks
	csp clinical-check --sap $(SAP) --db $(DB)

tlf:             ## Render TLFs from QC'd results
	csp tlf --sap $(SAP)

pipeline:        ## Everything, end to end
	csp pipeline --sap $(SAP) --db $(DB)

test: test-py test-r ## All tests

test-py:         ## Python tests + coverage
	pytest --cov=csp

test-r:          ## R tests
	Rscript -e 'testthat::test_dir("R/cspR/tests/testthat", package = "cspR", load_package = "installed")'

lint:            ## Static checks
	ruff check python
	Rscript -e 'if (requireNamespace("lintr", quietly = TRUE)) lintr::lint_dir("R/cspR/R")'

clean:           ## Remove generated data and outputs
	rm -rf outputs data/reporting .pytest_cache .coverage
