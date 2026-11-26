# scripts/baselines/m1_twin.R - R emulation of legacy_models/m1_cc_pd_sas/code/m1_pd_scorecard.sas
#
# Spec 02 Appendix B (verified 5 Nov 2026), base R only. The computation below is Appendix B unchanged;
# only the export section is extended so the files mirror what the SAS program's %EXP calls write
# (same file names, SAS column names and order). This script lives OUTSIDE legacy_models/ on purpose:
# it states the modelled response explicitly, and the agents must not see that (D-015, D-022, C16).
#
# Usage:
#   Rscript scripts/baselines/m1_twin.R data/prepared/m1_taiwan_prepared.csv legacy_models/m1_cc_pd_sas/baseline
# Writes: coefficients.csv, scored.csv, score_bands.csv, ifrs9_pd_feed.csv, logs/m1_twin_run.log

args <- commandArgs(trailingOnly = TRUE); d <- read.csv(args[1], stringsAsFactors = FALSE); outdir <- args[2]
sas_round <- function(x) sign(x) * floor(abs(x) + 0.5)                    # SAS ROUND: half away from zero
woe_lt <- function(x, edges, woe) {                                       # SAS chain: IF x < e1 ... ELSE
  w <- rep(woe[length(woe)], length(x)); for (k in rev(seq_along(edges))) w[x < edges[k]] <- woe[k]; w }
P <- as.matrix(d[, c("PAY_0","PAY_2","PAY_3","PAY_4","PAY_5","PAY_6")])
d$DLQ_CUR <- pmax(d$PAY_0, 0); d$DLQ_MAX5 <- pmax(apply(P[, 2:6], 1, max), 0)
d$DLQ_CNT6 <- rowSums(P >= 1); d$REV_CNT6 <- rowSums(P == 0); d$NOUSE_CNT6 <- rowSums(P == -2); d$PIF_CNT6 <- rowSums(P == -1)
d$UTIL_M1 <- d$BILL_AMT1 / d$LIMIT_BAL
d$PAYR_M1 <- ifelse(d$BILL_AMT2 > 0, d$PAY_AMT1 / pmax(d$BILL_AMT2, 1), -1)
d$PAYAMT_AVG3 <- (d$PAY_AMT1 + d$PAY_AMT2 + d$PAY_AMT3) / 3; d$BAL_GRW3 <- (d$BILL_AMT1 - d$BILL_AMT4) / d$LIMIT_BAL
B <- list(DLQ_CUR = list(c(1, 2, 3), c(0.4855, -0.5889, -2.0936, -2.3241)),
  DLQ_MAX5 = list(c(1, 3), c(0.4678, -0.9901, -1.7896)),       DLQ_CNT6 = list(c(1, 2, 4), c(0.6834, -0.4844, -1.0857, -1.9165)),
  REV_CNT6 = list(c(1, 4, 6), c(-0.2037, -0.4021, -0.2960, 0.8384)), NOUSE_CNT6 = list(c(1, 4), c(-0.0432, 0.0917, 0.1937)),
  PIF_CNT6 = list(c(1, 4), c(-0.1271, 0.1900, 0.3164)),       UTIL_M1 = list(c(0.05, 0.30, 0.60, 0.90), c(0.0784, 0.4421, -0.0353, -0.2725, -0.2664)),
  PAYR_M1 = list(c(0, 0.04, 0.10, 0.50, 1), c(-0.0949, -0.5857, 0.0441, 0.0535, 0.2702, 0.4655)),
  LIMIT_BAL = list(c(50000, 100000, 200000, 360000), c(-0.6945, -0.2207, 0.0985, 0.3269, 0.5370)),
  AGE = list(c(25, 30, 35, 45, 55), c(-0.1666, 0.0756, 0.1855, 0.0048, -0.1506, -0.3676)),
  PAYAMT_AVG3 = list(c(1000, 3000, 10000), c(-0.4702, -0.1844, 0.3657, 0.7789)),
  BAL_GRW3 = list(c(-0.10, 0.10, 0.30), c(-0.2343, -0.0224, 0.3404, 0.0215)))
for (v in names(B)) d[[paste0("W_", v)]] <- woe_lt(d[[v]], B[[v]][[1]], B[[v]][[2]])
wv <- paste0("W_", names(B))
fit <- glm(reformulate(wv, response = "I(1 - BAD_FLAG)"), family = binomial, data = d[d$SPLIT == "DEV", ],
           control = glm.control(epsilon = 1e-12, maxit = 50))                      # P(BAD=0), like SAS
OFFSET <- 487.1229; FACTOR <- 28.8539; CUTOFF <- 520; PMA_F <- 1.15
d$XB <- as.vector(model.matrix(reformulate(wv), d) %*% coef(fit)); d$P_GOOD <- plogis(d$XB); d$PD <- 1 - d$P_GOOD
d$PD_ADJ <- pmin(d$PD * PMA_F, 0.9999); d$SCORE <- sas_round(OFFSET + FACTOR * log((1 - d$PD_ADJ) / d$PD_ADJ))
d$BAND <- as.character(cut(d$SCORE, c(-Inf, 480, 500, 520, 540, 560, Inf), right = FALSE, labels = c("F","E","D","C","B","A")))
d$DECISION <- ifelse(d$SCORE >= CUTOFF, "APPROVE", "DECLINE"); d$OVR_CODE <- ""
r1 <- d$UTIL_M1 >= 1 & d$DECISION == "APPROVE"; d$DECISION[r1] <- "DECLINE"; d$OVR_CODE[r1] <- "P01"
r2 <- d$LIMIT_BAL >= 500000 & d$DECISION == "DECLINE" & d$DLQ_CUR < 2 & d$SCORE >= CUTOFF - 15
d$DECISION[r2] <- "APPROVE"; d$OVR_CODE[r2] <- "V01"

# ---- exports: same files, column names and order as the SAS %EXP calls ------------------------------
# MODVARS order in m1_pd_scorecard.sas (AGE after PAYAMT_AVG3); the fit above is unchanged.
sas_vars <- c("Intercept", paste0("W_", c("DLQ_CUR", "DLQ_MAX5", "DLQ_CNT6", "REV_CNT6", "NOUSE_CNT6", "PIF_CNT6",
              "UTIL_M1", "PAYR_M1", "LIMIT_BAL", "PAYAMT_AVG3", "AGE", "BAL_GRW3")))
g17 <- function(x) sprintf("%.17g", x)
dir.create(file.path(outdir, "logs"), showWarnings = FALSE, recursive = TRUE)
co <- summary(fit)$coefficients; rownames(co) <- sub("^\\(Intercept\\)$", "Intercept", rownames(co)); co <- co[sas_vars, ]
write.csv(data.frame(Variable = rownames(co), DF = 1L, Estimate = g17(co[, 1]), StdErr = g17(co[, 2]),
                     WaldChiSq = g17(co[, 3]^2), ProbChiSq = g17(pchisq(co[, 3]^2, df = 1, lower.tail = FALSE))),
          file.path(outdir, "coefficients.csv"), row.names = FALSE, quote = FALSE)
d$PHAT <- d$P_GOOD                                                          # SAS: output out=SCORED p=PHAT
sc <- d[, c("ID", "SPLIT", "OBS_MONTH", "BAD_FLAG", sas_vars[-1], "XB", "PHAT", "PD", "PD_ADJ", "SCORE", "BAND",
            "DECISION", "OVR_CODE")]
num <- sapply(sc, is.double); sc[num] <- lapply(sc[num], g17)
write.csv(sc, file.path(outdir, "scored.csv"), row.names = FALSE, quote = FALSE)
grp <- unique(d[, c("SPLIT", "BAND")]); grp <- grp[order(grp$SPLIT, grp$BAND), ]
bands <- do.call(rbind, lapply(seq_len(nrow(grp)), function(i) {
  s <- d[d$SPLIT == grp$SPLIT[i] & d$BAND == grp$BAND[i], ]
  data.frame(SPLIT = grp$SPLIT[i], BAND = grp$BAND[i], N = nrow(s), N_BAD = sum(s$BAD_FLAG),
             BAD_RATE = g17(mean(s$BAD_FLAG)), SCORE_MIN = g17(min(s$SCORE)), SCORE_MAX = g17(max(s$SCORE)))
}))
write.csv(bands, file.path(outdir, "score_bands.csv"), row.names = FALSE, quote = FALSE)
write.csv(data.frame(ID = d$ID, OBS_MONTH = d$OBS_MONTH, PD_ADJ = g17(d$PD_ADJ)),
          file.path(outdir, "ifrs9_pd_feed.csv"), row.names = FALSE, quote = FALSE)

# ---- engine log (facts only; no timestamps or local paths, so a re-run is byte-identical) -----------
n_split <- table(factor(d$SPLIT, levels = c("DEV", "HOLDOUT", "OOT")))
log_lines <- c(
  "M1 baseline run: R emulation of code/m1_pd_scorecard.sas (provisional baseline, D-022)",
  paste("engine:", R.version.string), paste("platform:", R.version$platform),
  sprintf("input: %s (%d rows, %d columns)", basename(args[1]), nrow(d), ncol(read.csv(args[1], nrows = 1))),
  sprintf("rows by SPLIT: DEV %d, HOLDOUT %d, OOT %d", n_split[["DEV"]], n_split[["HOLDOUT"]], n_split[["OOT"]]),
  sprintf("model: binary logistic regression on %d WoE inputs plus intercept; fitted on DEV (%d rows used)",
          length(wv), nrow(fit$model)),
  sprintf("convergence: converged=%s after %d Fisher scoring iterations (epsilon 1e-12)", fit$converged, fit$iter),
  sprintf("-2 log L: intercept only %.4f, with covariates %.4f", fit$null.deviance, fit$deviance),
  sprintf("constants: OFFSET %s FACTOR %s CUTOFF %s PMA_F %s", OFFSET, FACTOR, CUTOFF, PMA_F),
  sprintf("decisions: APPROVE %d, DECLINE %d; OVR_CODE P01 %d, V01 %d",
          sum(d$DECISION == "APPROVE"), sum(d$DECISION == "DECLINE"), sum(d$OVR_CODE == "P01"), sum(d$OVR_CODE == "V01")),
  "files: coefficients.csv scored.csv score_bands.csv ifrs9_pd_feed.csv")
writeLines(log_lines, file.path(outdir, "logs", "m1_twin_run.log"))
cat(log_lines, sep = "\n")
