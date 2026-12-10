# Locate repo-level config regardless of whether tests run via R CMD check,
# devtools::test(), or testthat::test_dir() from the repo root.
find_repo_root <- function() {
  d <- normalizePath(getwd())
  for (i in 1:8) {
    if (file.exists(file.path(d, "config", "method_rules.yaml"))) return(d)
    d <- dirname(d)
  }
  Sys.getenv("CSP_REPO_ROOT", unset = NA)
}
repo_root <- find_repo_root()
skip_if_no_repo <- function() if (is.na(repo_root)) testthat::skip("repo config not found")
