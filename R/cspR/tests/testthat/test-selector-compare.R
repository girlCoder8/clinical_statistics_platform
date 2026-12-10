test_that("method selector applies the shared knowledge base", {
  skip_if_no_repo()
  rules <- file.path(repo_root, "config", "method_rules.yaml")
  expect_equal(select_method("continuous", repeated_measures = TRUE, rules_path = rules)$rule_id, "CONT-MMRM")
  expect_equal(select_method("binary", stratified = TRUE, rules_path = rules)$rule_id, "BIN-CMH")
  expect_equal(select_method("time_to_event", proportional_hazards = FALSE, rules_path = rules)$rule_id, "TTE-NONPH")
  ni <- select_method("binary", noninferiority = TRUE, rules_path = rules)
  expect_true("noninferiority" %in% names(ni$modifiers))
})

test_that("qc_compare classifies rows", {
  p <- data.frame(analysis_id = "A", group = "g", parameter = "p", statistic = c("x", "y", "z"),
                  value = c(1, 2, NA))
  q <- data.frame(analysis_id = "A", group = "g", parameter = "p", statistic = c("x", "y", "z", "w"),
                  value = c(1, 2.5, NA, 4))
  m <- qc_compare(p, q)
  expect_equal(m$status[m$statistic == "x"], "MATCH")
  expect_equal(m$status[m$statistic == "y"], "MISMATCH")
  expect_equal(m$status[m$statistic == "z"], "MATCH")
  expect_equal(m$status[m$statistic == "w"], "ONLY_IN_QC")
})

test_that("SAP loads and validates", {
  skip_if_no_repo()
  sap <- load_sap(file.path(repo_root, "config", "sap", "STUDY-001.yaml"))
  expect_equal(sap$study$id, "STUDY-001")
  expect_true(length(sap$analyses) >= 5)
})
