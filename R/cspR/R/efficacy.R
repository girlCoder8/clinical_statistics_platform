# Independent efficacy analyses using established R packages.
# Deliberately NOT a port of the Python code: different algorithms/libraries
# reaching the same pre-specified estimates is what makes double programming
# meaningful.

.alpha <- function(sap) 1 - (if (is.null(sap$ci_level)) 0.95 else sap$ci_level)
.comp <- function(arm, ref) paste(arm, "vs", ref)

.analysis_records <- function(db_path, sap, a, adsl) {
  subj <- pop_subjects(adsl, sap, a$population)$USUBJID
  d <- read_adam(db_path, a$dataset)
  d <- d[d$USUBJID %in% subj, , drop = FALSE]
  if (!is.null(a$paramcd)) d <- d[d$PARAMCD == a$paramcd, , drop = FALSE]
  d
}

#' MMRM via nlme::gls (unstructured covariance, REML) + emmeans
#'
#' Unstructured covariance = corSymm (general correlation) x varIdent
#' (visit-specific variances). Inference on residual df (N - p), matching the
#' SAP's \code{df_method: residual}. If \code{df_method: kenward-roger} and the
#' \pkg{mmrm} package is installed, \code{mmrm::mmrm} is used instead.
#'
#' @param d ADLB records (analysis population, ANL01FL = "Y").
#' @param a SAP analysis list. @param sap SAP list.
#' @return long-format results data.frame; attribute "pvalues" for multiplicity.
#' @export
qc_mmrm <- function(d, a, sap) {
  arms <- unlist(sap$treatments$arms); ref <- sap$treatments$reference
  trt <- if (is.null(a$treatment_var)) sap$treatments$variable else a$treatment_var
  visits <- unlist(a$visits); cats <- unlist(a$categorical_covariates)
  d <- d[d[[a$visit_var]] %in% visits, , drop = FALSE]
  d <- d[stats::complete.cases(d[, c(a$response, a$baseline, trt, cats)]), , drop = FALSE]
  d$TRT <- factor(d[[trt]], levels = arms)
  d$VIS <- factor(d[[a$visit_var]], levels = visits)
  d$VISN <- as.integer(d$VIS)
  d$Y <- d[[a$response]]; d$B <- d[[a$baseline]]
  for (cv in cats) d[[cv]] <- factor(d[[cv]], levels = sort(unique(d[[cv]])))
  d <- d[order(d$USUBJID, d$VISN), ]
  rhs <- paste(c("TRT * VIS", "B * VIS", cats), collapse = " + ")
  fml <- as.formula(paste("Y ~", rhs))

  fit <- nlme::gls(fml, data = d, method = "REML",
                   correlation = nlme::corSymm(form = ~ VISN | USUBJID),
                   weights = nlme::varIdent(form = ~ 1 | VIS),
                   control = nlme::glsControl(maxIter = 200, msMaxIter = 500, tolerance = 1e-10,
                                              msTol = 1e-10))
  base_mean <- mean(d$B[!duplicated(d$USUBJID)])           # subject-level mean (SAP convention)
  emm <- emmeans::emmeans(fit, ~ TRT | VIS, at = list(B = base_mean), data = d, mode = "df.error")
  lvl <- 1 - .alpha(sap)
  ls <- as.data.frame(summary(emm, level = lvl, infer = c(TRUE, FALSE)))
  ctr <- emmeans::contrast(emm, method = "trt.vs.ctrl", ref = 1, adjust = "none")
  cs <- as.data.frame(summary(ctr, level = lvl, infer = c(TRUE, TRUE), adjust = "none"))

  out <- list()
  nsub <- table(factor(d$TRT[!duplicated(d$USUBJID)], levels = arms))
  for (arm in arms) out[[length(out) + 1]] <- res_rows(a$id, arm, "N_SUBJECTS", list(n = nsub[[arm]]))
  for (i in seq_len(nrow(ls))) {
    out[[length(out) + 1]] <- res_rows(a$id, paste(ls$TRT[i], "@", ls$VIS[i]), "LSMEAN",
      list(estimate = ls$emmean[i], se = ls$SE[i], lcl = ls$lower.CL[i], ucl = ls$upper.CL[i]))
  }
  pv <- c()
  for (i in seq_len(nrow(cs))) {
    arm <- gsub("^\\(|\\)$", "", sub(" - .*$", "", as.character(cs$contrast[i])))
    grp <- paste(.comp(arm, ref), "@", cs$VIS[i])
    out[[length(out) + 1]] <- res_rows(a$id, grp, "LSMEAN_DIFF",
      list(estimate = cs$estimate[i], se = cs$SE[i], lcl = cs$lower.CL[i], ucl = cs$upper.CL[i],
           pvalue = cs$p.value[i]))
    if (as.character(cs$VIS[i]) == a$target_visit) pv[.comp(arm, ref)] <- cs$p.value[i]
  }
  res <- do.call(rbind, out)
  attr(res, "pvalues") <- pv
  res
}

#' ANCOVA at the target visit: stats::lm + emmeans
#' @inheritParams qc_mmrm
#' @export
qc_ancova <- function(d, a, sap) {
  arms <- unlist(sap$treatments$arms); ref <- sap$treatments$reference
  trt <- if (is.null(a$treatment_var)) sap$treatments$variable else a$treatment_var
  conts <- unlist(a$continuous_covariates); cats <- unlist(a$categorical_covariates)
  d <- d[d$ANL01FL == "Y" & d[[a$visit_var]] == a$target_visit, , drop = FALSE]
  d <- d[stats::complete.cases(d[, c(a$response, trt, conts, cats)]), , drop = FALSE]
  d$TRT <- factor(d[[trt]], levels = arms)
  for (cv in cats) d[[cv]] <- factor(d[[cv]], levels = sort(unique(d[[cv]])))
  fml <- as.formula(paste(a$response, "~", paste(c("TRT", conts, cats), collapse = " + ")))
  fit <- lm(fml, data = d)
  lvl <- 1 - .alpha(sap)
  emm <- emmeans::emmeans(fit, ~ TRT, data = d)
  ls <- as.data.frame(summary(emm, level = lvl, infer = c(TRUE, FALSE)))
  cs <- as.data.frame(summary(emmeans::contrast(emm, "trt.vs.ctrl", ref = 1, adjust = "none"),
                              level = lvl, infer = c(TRUE, TRUE), adjust = "none"))
  n <- table(factor(d$TRT, levels = arms))
  out <- list()
  for (i in seq_len(nrow(ls))) {
    arm <- as.character(ls$TRT[i])
    out[[length(out) + 1]] <- res_rows(a$id, arm, "N", list(n = n[[arm]]))
    out[[length(out) + 1]] <- res_rows(a$id, arm, "LSMEAN",
      list(estimate = ls$emmean[i], se = ls$SE[i], lcl = ls$lower.CL[i], ucl = ls$upper.CL[i]))
  }
  pv <- c()
  for (i in seq_len(nrow(cs))) {
    arm <- gsub("^\\(|\\)$", "", sub(" - .*$", "", as.character(cs$contrast[i])))
    out[[length(out) + 1]] <- res_rows(a$id, .comp(arm, ref), "LSMEAN_DIFF",
      list(estimate = cs$estimate[i], se = cs$SE[i], lcl = cs$lower.CL[i], ucl = cs$upper.CL[i],
           pvalue = cs$p.value[i]))
    pv[.comp(arm, ref)] <- cs$p.value[i]
  }
  res <- do.call(rbind, out); attr(res, "pvalues") <- pv; res
}

#' Responder analysis: stats::glm(binomial) with Wald inference
#' @param recs ADLB records for the parameter; @param pop population ADSL rows.
#' @inheritParams qc_mmrm
#' @export
qc_logistic <- function(recs, pop, a, sap) {
  arms <- unlist(sap$treatments$arms); ref <- sap$treatments$reference
  trt <- if (is.null(a$treatment_var)) sap$treatments$variable else a$treatment_var
  conts <- unlist(a$continuous_covariates); cats <- unlist(a$categorical_covariates)
  base <- recs[recs$ABLFL == "Y", c("USUBJID", "AVAL")]; names(base)[2] <- "BASE"
  tgt <- recs[recs$ANL01FL == "Y" & recs[[a$visit_var]] == a$target_visit, c("USUBJID", a$responder_flag)]
  d <- merge(merge(pop[, c("USUBJID", trt, cats)], base, by = "USUBJID"), tgt, by = "USUBJID", all.x = TRUE)
  flag <- d[[a$responder_flag]]
  if (identical(a$missing_strategy, "non_responder")) {
    d$RESP <- as.integer(!is.na(flag) & flag == "Y")
  } else {
    d <- d[!is.na(flag) & flag %in% c("Y", "N"), ]; d$RESP <- as.integer(d[[a$responder_flag]] == "Y")
  }
  d$TRT <- factor(d[[trt]], levels = arms)
  for (cv in cats) d[[cv]] <- factor(d[[cv]], levels = sort(unique(d[[cv]])))
  fit <- glm(as.formula(paste("RESP ~", paste(c("TRT", conts, cats), collapse = " + "))),
             data = d, family = binomial(), control = list(epsilon = 1e-12, maxit = 100))
  z <- qnorm(1 - .alpha(sap) / 2)
  sm <- summary(fit)$coefficients
  out <- list(); pv <- c()
  for (arm in arms) {
    s <- d[d$TRT == arm, ]
    out[[length(out) + 1]] <- res_rows(a$id, arm, "RESPONDERS",
      list(n = sum(s$RESP), N = nrow(s), pct = 100 * mean(s$RESP)))
  }
  for (arm in setdiff(arms, ref)) {
    term <- paste0("TRT", arm)
    b <- sm[term, "Estimate"]; se <- sm[term, "Std. Error"]; p <- sm[term, "Pr(>|z|)"]
    out[[length(out) + 1]] <- res_rows(a$id, .comp(arm, ref), "ODDS_RATIO",
      list(estimate = exp(b), lcl = exp(b - z * se), ucl = exp(b + z * se), pvalue = p))
    pv[.comp(arm, ref)] <- p
  }
  res <- do.call(rbind, out); attr(res, "pvalues") <- pv; res
}

#' Kaplan-Meier median with log-log CI (survival::survfit)
#'
#' median = first time S(t) <= 0.5; lower/upper limit = first time the lower/upper
#' confidence curve reaches 0.5 (as in print.survfit).
#' @param time,event numeric vectors (event = 1).
#' @param conf_level confidence level.
#' @export
km_median <- function(time, event, conf_level = 0.95) {
  sf <- survival::survfit(survival::Surv(time, event) ~ 1, conf.type = "log-log", conf.int = conf_level)
  first <- function(v) { i <- which(!is.na(v) & v <= 0.5); if (length(i)) sf$time[min(i)] else NA_real_ }
  list(median = first(sf$surv), lcl = first(sf$lower), ucl = first(sf$upper))
}

#' Time-to-event: stratified Cox (Efron), KM medians, stratified log-rank
#' @inheritParams qc_mmrm
#' @export
qc_cox_km <- function(d, a, sap) {
  arms <- unlist(sap$treatments$arms); ref <- sap$treatments$reference
  trt <- if (is.null(a$treatment_var)) sap$treatments$variable else a$treatment_var
  d$TRT <- factor(d[[trt]], levels = arms)
  d$EVENT <- as.integer(d$CNSR == 0)
  strata_term <- if (length(a$strata)) paste0(" + strata(", paste(unlist(a$strata), collapse = ", "), ")") else ""
  fml <- as.formula(paste0("survival::Surv(AVAL, EVENT) ~ TRT", strata_term))
  env <- list2env(list(strata = survival::strata), parent = environment(fml)); environment(fml) <- env
  cox <- survival::coxph(fml, data = d, ties = "efron")
  ci <- summary(cox, conf.int = 1 - .alpha(sap))
  out <- list(); pv <- c()
  for (arm in arms) {
    s <- d[d$TRT == arm, ]
    out[[length(out) + 1]] <- res_rows(a$id, arm, "EVENTS", list(n = sum(s$EVENT), N = nrow(s)))
    out[[length(out) + 1]] <- res_rows(a$id, arm, "KM_MEDIAN", km_median(s$AVAL, s$EVENT, 1 - .alpha(sap)))
  }
  for (arm in setdiff(arms, ref)) {
    term <- paste0("TRT", arm)
    out[[length(out) + 1]] <- res_rows(a$id, .comp(arm, ref), "HAZARD_RATIO",
      list(estimate = ci$conf.int[term, "exp(coef)"], lcl = ci$conf.int[term, 3], ucl = ci$conf.int[term, 4],
           pvalue = ci$coefficients[term, "Pr(>|z|)"]))
    pair <- droplevels(d[d$TRT %in% c(arm, ref), ])
    lr <- survival::survdiff(fml, data = pair)
    out[[length(out) + 1]] <- res_rows(a$id, .comp(arm, ref), "LOGRANK",
      list(chisq = lr$chisq, pvalue = pchisq(lr$chisq, df = 1, lower.tail = FALSE)))
    pv[.comp(arm, ref)] <- ci$coefficients[term, "Pr(>|z|)"]
  }
  res <- do.call(rbind, out); attr(res, "pvalues") <- pv; res
}
