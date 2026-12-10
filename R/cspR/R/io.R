#' Load the machine-readable SAP
#'
#' @param path Path to the SAP YAML file.
#' @return A list mirroring the YAML structure.
#' @export
load_sap <- function(path) {
  sap <- read_yaml_utf8(path)
  stopifnot(!is.null(sap$study$id), !is.null(sap$treatments$arms), length(sap$analyses) > 0)
  ids <- vapply(sap$analyses, function(a) a$id, character(1))
  if (anyDuplicated(ids)) stop("Duplicate analysis ids in SAP")
  sap
}

#' Read an ADaM dataset from the reporting database
#'
#' Dates are stored as ISO-8601 text and converted back to Date.
#'
#' @param db_path Path to the SQLite reporting database.
#' @param name Dataset name, e.g. "ADSL".
#' @return data.frame
#' @export
read_adam <- function(db_path, name) {
  con <- DBI::dbConnect(RSQLite::SQLite(), db_path, flags = RSQLite::SQLITE_RO)
  on.exit(DBI::dbDisconnect(con), add = TRUE)
  df <- DBI::dbReadTable(con, paste0("adam_", tolower(name)))
  for (v in intersect(c("TRTSDT", "TRTEDT", "ADT", "STARTDT", "ASTDT"), names(df))) {
    df[[v]] <- as.Date(df[[v]])
  }
  df
}

#' Subjects in an analysis population
#'
#' @param adsl ADSL data.frame.
#' @param sap SAP list.
#' @param pop Population key, e.g. "FAS".
#' @return ADSL rows for the population.
#' @export
pop_subjects <- function(adsl, sap, pop) {
  flag <- sap$populations[[pop]]$flag
  adsl[!is.na(adsl[[flag]]) & adsl[[flag]] == "Y", , drop = FALSE]
}

# Internal: assemble long-format result rows -------------------------------
res_rows <- function(aid, group, parameter, stats) {
  data.frame(analysis_id = aid, group = group, parameter = parameter,
             statistic = names(stats), value = as.numeric(unlist(stats)),
             stringsAsFactors = FALSE, row.names = NULL)
}

# Internal: locale-independent UTF-8 YAML reader (C/POSIX locales mangle non-ASCII)
read_yaml_utf8 <- function(path) {
  con <- file(path, encoding = "UTF-8")
  on.exit(close(con), add = TRUE)
  yaml::yaml.load(paste(readLines(con, warn = FALSE), collapse = "\n"))
}
