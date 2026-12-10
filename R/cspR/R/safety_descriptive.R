.n_pct <- function(subjects, pop, trt, arm) {
  ids <- pop$USUBJID[pop[[trt]] == arm]
  n <- length(intersect(unique(subjects), ids)); N <- length(ids)
  list(n = n, pct = if (N > 0) 100 * n / N else NA_real_)
}

#' TEAE overview (subjects with >= 1 event per category)
#' @param adae ADAE; @param pop population ADSL rows; @param a analysis; @param sap SAP.
#' @export
qc_ae_overview <- function(adae, pop, a, sap) {
  arms <- unlist(sap$treatments$arms)
  trt <- if (is.null(a$treatment_var)) "TRT01A" else a$treatment_var
  te <- adae[!is.na(adae$TRTEMFL) & adae$TRTEMFL == "Y", ]
  cats <- list(
    "Any TEAE" = te$USUBJID,
    "Any serious TEAE" = te$USUBJID[te$AESER == "Y"],
    "Any drug-related TEAE" = te$USUBJID[te$AEREL == "RELATED"],
    "Any severe TEAE" = te$USUBJID[te$AESEV == "SEVERE"],
    "TEAE leading to study drug discontinuation" = te$USUBJID[te$AEACN == "DRUG WITHDRAWN"])
  out <- list()
  for (cat in names(cats)) for (arm in arms)
    out[[length(out) + 1]] <- res_rows(a$id, arm, cat, .n_pct(cats[[cat]], pop, trt, arm))
  do.call(rbind, out)
}

#' TEAE incidence by SOC and PT
#' @inheritParams qc_ae_overview
#' @export
qc_ae_soc_pt <- function(adae, pop, a, sap) {
  arms <- unlist(sap$treatments$arms)
  trt <- if (is.null(a$treatment_var)) "TRT01A" else a$treatment_var
  te <- adae[!is.na(adae$TRTEMFL) & adae$TRTEMFL == "Y" & adae$USUBJID %in% pop$USUBJID, ]
  out <- list()
  for (soc in unique(te$AEBODSYS)) {
    s <- te[te$AEBODSYS == soc, ]
    for (arm in arms) out[[length(out) + 1]] <- res_rows(a$id, arm, soc, .n_pct(s$USUBJID, pop, trt, arm))
    for (pt in unique(s$AEDECOD)) {
      p <- s[s$AEDECOD == pt, ]
      for (arm in arms)
        out[[length(out) + 1]] <- res_rows(a$id, arm, paste(soc, "|", pt), .n_pct(p$USUBJID, pop, trt, arm))
    }
  }
  do.call(rbind, out)
}

#' Demographic and baseline summaries
#' @param pop population ADSL rows; @param a analysis; @param sap SAP.
#' @export
qc_demographics <- function(pop, a, sap) {
  arms <- unlist(sap$treatments$arms)
  trt <- if (is.null(a$treatment_var)) sap$treatments$variable else a$treatment_var
  groups <- c(arms, "Total")
  sel <- function(g) if (g == "Total") pop else pop[pop[[trt]] == g, ]
  out <- list()
  for (v in unlist(a$continuous)) for (g in groups) {
    x <- sel(g)[[v]]; x <- x[!is.na(x)]
    out[[length(out) + 1]] <- res_rows(a$id, g, v, list(n = length(x), mean = mean(x), sd = sd(x),
                                                        median = median(x), min = min(x), max = max(x)))
  }
  for (v in unlist(a$categorical)) {
    levs <- sort(unique(pop[[v]][!is.na(pop[[v]])]), method = "radix")
    for (g in groups) {
      s <- sel(g); N <- nrow(s)
      for (lv in levs) {
        n <- sum(s[[v]] == lv, na.rm = TRUE)
        out[[length(out) + 1]] <- res_rows(a$id, g, paste0(v, "=", lv), list(n = n, pct = 100 * n / N))
      }
    }
  }
  do.call(rbind, out)
}
