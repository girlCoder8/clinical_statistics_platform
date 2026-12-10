#' Execute the SAP (independent R QC implementation)
#'
#' @param sap_path SAP YAML. @param db_path reporting DB. @param out_dir output folder.
#' @return long-format results data.frame (also written to out_dir/results.csv).
#' @export
run_sap <- function(sap_path, db_path, out_dir) {
  dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)
  sap <- load_sap(sap_path)
  adsl <- read_adam(db_path, "ADSL")
  ref <- sap$treatments$reference
  results <- list(); status <- list(); pvals <- list()
  logf <- file.path(out_dir, "run_sap.log")
  cat(sprintf("%s | SAP %s v%s | DB %s\n", format(Sys.time(), "%Y-%m-%d %H:%M:%S"), sap$study$id,
              sap$study$sap_version, db_path), file = logf)

  for (a in sap$analyses) {
    r <- tryCatch({
      pop <- pop_subjects(adsl, sap, a$population)
      switch(a$type,
        mmrm = qc_mmrm(.analysis_records(db_path, sap, a, adsl) |> (\(d) d[d$ANL01FL == "Y", ])(), a, sap),
        ancova = qc_ancova(.analysis_records(db_path, sap, a, adsl), a, sap),
        logistic = qc_logistic(.analysis_records(db_path, sap, a, adsl), pop, a, sap),
        cox_km = qc_cox_km(.analysis_records(db_path, sap, a, adsl), a, sap),
        ae_overview = qc_ae_overview(read_adam(db_path, "ADAE"), pop, a, sap),
        ae_soc_pt = qc_ae_soc_pt(read_adam(db_path, "ADAE"), pop, a, sap),
        demographics = qc_demographics(pop, a, sap),
        stop("Unknown analysis type: ", a$type))
    }, error = function(e) e)
    if (inherits(r, "error")) {
      status[[length(status) + 1]] <- data.frame(analysis_id = a$id, type = a$type, status = "FAILED",
                                                 n_rows = 0, message = conditionMessage(r))
      cat(sprintf("%-7s %-12s FAILED: %s\n", a$id, a$type, conditionMessage(r)), file = logf, append = TRUE)
      next
    }
    pv <- attr(r, "pvalues")
    if (length(pv)) pvals[[length(pvals) + 1]] <- data.frame(analysis_id = a$id, comparison = names(pv),
                                                             p = unname(pv), stringsAsFactors = FALSE)
    attr(r, "pvalues") <- NULL
    results[[length(results) + 1]] <- r
    status[[length(status) + 1]] <- data.frame(analysis_id = a$id, type = a$type, status = "OK",
                                               n_rows = nrow(r), message = "")
    cat(sprintf("%-7s %-12s OK (%d rows)\n", a$id, a$type, nrow(r)), file = logf, append = TRUE)
  }

  fams <- sap$multiplicity$families
  if (length(fams) && length(pvals)) {
    mt <- gatekeep(fams, do.call(rbind, pvals), alpha = sap$alpha)
    write.csv(mt, file.path(out_dir, "multiplicity.csv"), row.names = FALSE)
    for (i in seq_len(nrow(mt))) {
      results[[length(results) + 1]] <- res_rows(mt$analysis_id[i], mt$comparison[i], "MULTIPLICITY",
        list(adj_pvalue = mt$adj_p[i], rejected = as.numeric(mt$rejected[i])))
    }
  }
  res <- do.call(rbind, results)
  out <- res
  out$value <- ifelse(is.na(res$value), NA_character_, formatC(res$value, digits = 15, format = "g"))
  out$value <- trimws(out$value)
  utils::write.csv(out, file.path(out_dir, "results.csv"), row.names = FALSE, na = "NA")
  st <- do.call(rbind, status)
  write.csv(st, file.path(out_dir, "analysis_status.csv"), row.names = FALSE)
  meta <- list(implementation = "R", package = "cspR", package_version = as.character(.pkg_version()),
               r_version = R.version.string, run_utc = format(Sys.time(), tz = "UTC", usetz = TRUE),
               sap_file = sap_path, sap_version = sap$study$sap_version, db_file = db_path,
               packages = vapply(c("nlme", "emmeans", "survival"), function(p) as.character(utils::packageVersion(p)),
                                 character(1)))
  jsonlite::write_json(meta, file.path(out_dir, "run_metadata.json"), auto_unbox = TRUE, pretty = TRUE)
  invisible(res)
}

.pkg_version <- function() {
  tryCatch(utils::packageVersion("cspR"), error = function(e) "1.0.0 (sourced)")
}
