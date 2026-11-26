# scripts/baselines/m9_export.R - freeze what the scorecard package's vignette computes (M9, D-074).
#
# M9 is code written by others: the R chunks of the scorecard package's vignette "Developing a Credit Scorecard"
# (legacy_models/m9_scorecard_r/code/scorecard_demo.R), unchanged. Their code writes no files, so this script runs
# it as published and exports what it computed: the scored rows, coefficients and bins. It adds nothing to the
# model. It lives outside legacy_models/ so the agents never read it.
#
# Usage (from the repository root):
#   Rscript scripts/baselines/m9_export.R legacy_models/m9_scorecard_r data/prepared/m9_germancredit.csv
args <- commandArgs(trailingOnly = TRUE)
model_dir <- args[1]
data_out <- args[2]
out <- file.path(model_dir, "baseline")
dir.create(file.path(out, "logs"), showWarnings = FALSE, recursive = TRUE)

pdf(NULL)  # their perf_eva() and perf_psi() draw charts
log <- capture.output(source(file.path(model_dir, "code", "scorecard_demo.R"), echo = FALSE, print.eval = TRUE))

# Row IDs: the same split_df() call on the same rows plus an ID column; the split depends on the label and the
# seed only, which the check below confirms.
library(data.table)
dt_id <- copy(dt_f)[, app_id := .I]
ids <- split_df(dt_id, y = "creditability", ratios = c(0.6, 0.4), seed = 30)
for (s in names(dt_list)) stopifnot(isTRUE(all.equal(ids[[s]][, !"app_id"], dt_list[[s]], check.attributes = FALSE)))

g17 <- function(x) sprintf("%.17g", x)
split_name <- c(train = "DEV", test = "HOLDOUT")
scored <- rbindlist(lapply(names(dt_list), function(s) {
  woe <- dt_woe_list[[s]][, grep("_woe$", names(dt_woe_list[[s]]), value = TRUE), with = FALSE]
  setnames(woe, paste0("w_", sub("_woe$", "", names(woe))))
  data.table(app_id = ids[[s]]$app_id, split = split_name[[s]], creditability = dt_list[[s]]$creditability,
             woe, pd = pred_list[[s]], score = score_list[[s]]$score)
}))
setorder(scored, app_id)
num <- names(scored)[sapply(scored, is.double) & names(scored) != "score"]
fwrite(scored[, (num) := lapply(.SD, g17), .SDcols = num], file.path(out, "scored.csv"))

co <- summary(m2)$coefficients
fwrite(data.table(term = sub("_woe$", "", rownames(co)), estimate = g17(co[, 1]), std_error = g17(co[, 2])),
       file.path(out, "coefficients.csv"))
bins_dt <- rbindlist(bins_adj)
fwrite(bins_dt[, .(variable, bin, woe = g17(woe), count, bad_rate = g17(posprob))], file.path(out, "bins.csv"))

data("germancredit")
raw <- as.data.table(germancredit)[, app_id := .I]
raw <- merge(raw, scored[, .(app_id, split)], by = "app_id")
setcolorder(raw, c("app_id", "split"))
fwrite(raw, data_out)

writeLines(c(R.version.string, paste("scorecard", as.character(packageVersion("scorecard"))),
             paste("data.table", as.character(packageVersion("data.table"))), log),
           file.path(out, "logs", "run.log"))
cat("scored:", nrow(scored), " terms:", nrow(co), "\n")
