#' Rule-based statistical method selection
#'
#' Reads the shared knowledge base (config/method_rules.yaml) used by the
#' Python implementation and returns the highest-priority matching method,
#' alternatives, and design modifiers.
#'
#' @param endpoint_type continuous | binary | time_to_event | count | ordinal
#' @param design parallel | crossover | single_arm | cluster
#' @param rules_path path to method_rules.yaml
#' @param ... logical flags: repeated_measures, normal, small_sample, stratified,
#'   rare_events, proportional_hazards, overdispersed, noninferiority
#' @return list with method details
#' @export
select_method <- function(endpoint_type, design = "parallel", rules_path = "config/method_rules.yaml", ...) {
  spec <- utils::modifyList(list(endpoint_type = endpoint_type, design = design, repeated_measures = FALSE,
                                 normal = TRUE, small_sample = FALSE, stratified = FALSE, rare_events = FALSE,
                                 proportional_hazards = TRUE, overdispersed = FALSE, noninferiority = FALSE),
                            list(...))
  kb <- read_yaml_utf8(rules_path)
  matches <- Filter(function(r) all(vapply(names(r$when), function(k) identical(spec[[k]], r$when[[k]]),
                                           logical(1))), kb$rules)
  if (!length(matches)) stop("No method rule matches the endpoint specification")
  matches <- matches[order(vapply(matches, function(r) r$priority, numeric(1)))]
  top <- matches[[1]]
  mods <- list()
  for (f in c("noninferiority", "small_sample")) if (isTRUE(spec[[f]])) mods[[f]] <- unlist(kb$modifiers[[f]]$advice)
  if (spec$design == "cluster") mods$cluster <- unlist(kb$modifiers$cluster$advice)
  list(rule_id = top$id, method = top$method, estimate = top$estimate,
       r_implementation = top$r_implementation, python_implementation = top$python_implementation,
       assumptions = unlist(top$assumptions), sensitivity = unlist(top$sensitivity),
       alternatives = vapply(matches[-1], function(r) r$id, character(1)),
       modifiers = mods, references = unlist(top$references),
       estimand_prompts = unlist(kb$estimand_prompts))
}
