test_that("km_median follows the first-crossing rule and handles not-reached", {
  t <- c(1, 2, 3, 4, 5, 6); e <- c(1, 1, 1, 1, 1, 1)
  expect_equal(km_median(t, e)$median, 3)
  set.seed(3); tt <- ceiling(rexp(200, 1 / 100)); ee <- rbinom(200, 1, 0.8)
  m <- km_median(tt, ee)
  expect_true(m$lcl <= m$median && m$median <= m$ucl)
  # agrees with survival's own printed median CI
  tab <- summary(survival::survfit(survival::Surv(tt, ee) ~ 1, conf.type = "log-log"))$table
  expect_equal(c(m$median, m$lcl, m$ucl), unname(tab[c("median", "0.95LCL", "0.95UCL")]))
  nr <- km_median(c(10, 20, 30, 40), c(1, 0, 0, 0))
  expect_true(is.na(nr$median))
})

test_that("qc_cox_km returns HR, log-rank and medians for each arm", {
  set.seed(42)
  n <- 300
  d <- data.frame(USUBJID = seq_len(n), TRT01P = sample(c("P", "A"), n, TRUE),
                  REGION = sample(c("EU", "NA"), n, TRUE))
  d$AVAL <- ceiling(rexp(n, ifelse(d$TRT01P == "A", 1 / 200, 1 / 100)))
  d$CNSR <- as.integer(d$AVAL > 168); d$AVAL <- pmin(d$AVAL, 168)
  sap <- list(treatments = list(arms = list("P", "A"), reference = "P", variable = "TRT01P"), ci_level = 0.95)
  r <- qc_cox_km(d, list(id = "T", strata = list("REGION")), sap)
  hr <- r$value[r$parameter == "HAZARD_RATIO" & r$statistic == "estimate"]
  expect_true(hr > 0.3 && hr < 0.8)
  expect_setequal(unique(r$parameter), c("EVENTS", "KM_MEDIAN", "HAZARD_RATIO", "LOGRANK"))
})
