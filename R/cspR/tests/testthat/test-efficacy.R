make_sap <- function() list(treatments = list(arms = list("A", "B"), reference = "A", variable = "TRT01P"),
                            ci_level = 0.95)

test_that("ANCOVA difference equals the lm coefficient", {
  set.seed(1)
  n <- 200
  d <- data.frame(USUBJID = seq_len(n), TRT01P = sample(c("A", "B"), n, TRUE),
                  REGION = sample(c("X", "Y"), n, TRUE), BASE = rnorm(n, 8))
  d$CHG <- -0.5 * (d$TRT01P == "B") - 0.3 * (d$BASE - 8) + rnorm(n, 0, 0.5)
  d$ANL01FL <- "Y"; d$AVISIT <- "W24"
  a <- list(id = "E", response = "CHG", visit_var = "AVISIT", target_visit = "W24",
            continuous_covariates = list("BASE"), categorical_covariates = list("REGION"))
  r <- qc_ancova(d, a, make_sap())
  ref <- coef(lm(CHG ~ factor(TRT01P) + BASE + REGION, data = d))[2]
  est <- r$value[r$parameter == "LSMEAN_DIFF" & r$statistic == "estimate"]
  expect_equal(unname(est), unname(ref), tolerance = 1e-10)
  expect_equal(attr(r, "pvalues")[["B vs A"]], r$value[r$parameter == "LSMEAN_DIFF" & r$statistic == "pvalue"])
})

test_that("MMRM (gls, unstructured) recovers the treatment effect", {
  set.seed(2)
  n <- 150
  d <- data.frame(USUBJID = seq_len(n), TRT01P = sample(c("A", "B"), n, TRUE), BASE = rnorm(n, 8),
                  REGION = sample(c("X", "Y"), n, TRUE), AVISIT = "W24", ANL01FL = "Y")
  d$CHG <- -0.6 * (d$TRT01P == "B") + rnorm(n, 0, 0.5)
  a <- list(id = "M", response = "CHG", baseline = "BASE", visit_var = "AVISIT", visits = list("W24"),
            target_visit = "W24", categorical_covariates = list("REGION"))
  # corSymm needs >= 2 visits, so add a correlated earlier visit
  d2 <- rbind(d, transform(d, AVISIT = "W12", CHG = CHG / 2 + rnorm(n, 0, 0.3)))
  a$visits <- list("W12", "W24")
  r <- qc_mmrm(d2, a, make_sap())
  est <- r$value[r$group == "B vs A @ W24" & r$statistic == "estimate"]
  expect_true(abs(est + 0.6) < 0.25)
})
