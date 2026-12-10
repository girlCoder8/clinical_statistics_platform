test_that("gatekeeping blocks comparisons that failed the previous family", {
  fams <- list(list(name = "primary", method = "hochberg", analyses = list("P")),
               list(name = "secondary", method = "holm", analyses = list("S")))
  pv <- data.frame(analysis_id = c("P", "P", "S", "S"), comparison = c("low", "high", "low", "high"),
                   p = c(0.20, 0.001, 0.0001, 0.01), stringsAsFactors = FALSE)
  r <- gatekeep(fams, pv)
  expect_false(r$rejected[r$analysis_id == "P" & r$comparison == "low"])
  expect_true(r$rejected[r$analysis_id == "P" & r$comparison == "high"])
  expect_false(r$tested[r$analysis_id == "S" & r$comparison == "low"])
  expect_true(r$rejected[r$analysis_id == "S" & r$comparison == "high"])
})
