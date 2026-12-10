#' Hierarchical testing by comparison across ordered families
#'
#' Within a family the stated \code{stats::p.adjust} method is applied to the
#' testable hypotheses. A comparison is testable in family k only if it was
#' rejected in every analysis of family k-1.
#'
#' @param families list of lists with name, method, analyses.
#' @param pvals data.frame with columns analysis_id, comparison, p.
#' @param alpha significance level.
#' @return data.frame of hypotheses with adjusted p-values and decisions.
#' @export
gatekeep <- function(families, pvals, alpha = 0.05) {
  res <- list(); passed_prev <- NULL
  for (fam in families) {
    h <- pvals[pvals$analysis_id %in% unlist(fam$analyses), , drop = FALSE]
    if (!nrow(h)) next
    h$tested <- if (is.null(passed_prev)) TRUE else h$comparison %in% passed_prev
    h$adj_p <- NA_real_
    if (any(h$tested)) h$adj_p[h$tested] <- p.adjust(h$p[h$tested], method = fam$method)
    h$rejected <- h$tested & !is.na(h$adj_p) & h$adj_p <= alpha
    h$family <- fam$name
    res[[length(res) + 1]] <- h
    comps <- unique(h$comparison)
    passed_prev <- comps[vapply(comps, function(cm) all(h$rejected[h$comparison == cm]), logical(1))]
  }
  do.call(rbind, res)
}
