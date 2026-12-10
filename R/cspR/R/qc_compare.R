#' Compare two long-format result files (production vs QC)
#'
#' R-side counterpart of \code{csp qc-compare}, for teams where R is production
#' and Python is QC (roles can be swapped).
#'
#' @param primary,qc data.frames or CSV paths with columns analysis_id, group, parameter, statistic, value.
#' @param abs_tol,rel_tol tolerance: |a - b| <= abs_tol + rel_tol * |b|.
#' @return data.frame with status MATCH / MISMATCH / ONLY_IN_PRIMARY / ONLY_IN_QC.
#' @export
qc_compare <- function(primary, qc, abs_tol = 1e-6, rel_tol = 1e-6) {
  rd <- function(x) if (is.character(x)) read.csv(x, stringsAsFactors = FALSE, check.names = FALSE) else x
  p <- rd(primary); q <- rd(qc)
  keys <- c("analysis_id", "group", "parameter", "statistic")
  m <- merge(p, q, by = keys, all = TRUE, suffixes = c("_primary", "_qc"))
  a <- suppressWarnings(as.numeric(m$value_primary)); b <- suppressWarnings(as.numeric(m$value_qc))
  in_p <- paste(m[, keys[1]], m[, keys[2]], m[, keys[3]], m[, keys[4]]) %in%
    paste(p[, keys[1]], p[, keys[2]], p[, keys[3]], p[, keys[4]])
  in_q <- paste(m[, keys[1]], m[, keys[2]], m[, keys[3]], m[, keys[4]]) %in%
    paste(q[, keys[1]], q[, keys[2]], q[, keys[3]], q[, keys[4]])
  m$abs_diff <- abs(a - b)
  ok <- (is.na(a) & is.na(b)) | (!is.na(m$abs_diff) & m$abs_diff <= abs_tol + rel_tol * abs(b))
  m$status <- ifelse(!in_q, "ONLY_IN_PRIMARY", ifelse(!in_p, "ONLY_IN_QC", ifelse(ok, "MATCH", "MISMATCH")))
  m
}
