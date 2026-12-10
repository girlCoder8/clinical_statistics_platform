#!/usr/bin/env Rscript
# -----------------------------------------------------------------------------
# Independent QC run of the SAP.
# Usage: Rscript R/cspR/inst/scripts/run_sap.R --sap <yaml> --db <sqlite> --out <dir>
# Uses the installed cspR package if available; otherwise sources the package
# R/ folder so the script works straight from a fresh clone.
# -----------------------------------------------------------------------------
args <- commandArgs(trailingOnly = TRUE)
get_arg <- function(flag, default) {
  i <- match(flag, args)
  if (is.na(i) || i == length(args)) default else args[[i + 1]]
}
sap_path <- get_arg("--sap", "config/sap/STUDY-001.yaml")
db_path <- get_arg("--db", "data/reporting/STUDY-001.sqlite")
out_dir <- get_arg("--out", "outputs/r")

if (requireNamespace("cspR", quietly = TRUE)) {
  library(cspR)
} else {
  file_arg <- grep("^--file=", commandArgs(trailingOnly = FALSE), value = TRUE)
  script_dir <- dirname(normalizePath(sub("^--file=", "", file_arg)))
  pkg_r <- normalizePath(file.path(script_dir, "..", "..", "R"))
  for (f in list.files(pkg_r, pattern = "\\.R$", full.names = TRUE)) source(f)
}

res <- run_sap(sap_path, db_path, out_dir)
status <- read.csv(file.path(out_dir, "analysis_status.csv"))
print(status, row.names = FALSE)
cat(sprintf("R QC results: %d rows -> %s\n", nrow(res), file.path(out_dir, "results.csv")))
quit(status = as.integer(any(status$status != "OK")))
