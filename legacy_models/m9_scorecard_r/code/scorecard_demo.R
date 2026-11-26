library(scorecard)

data("germancredit")
str(germancredit)

dt_f <- var_filter(germancredit, y = "creditability")

dt_list <- split_df(dt_f, y = "creditability", ratios = c(0.6, 0.4), seed = 30)
label_list <- lapply(dt_list, function(x) x$creditability)

bins <- woebin(dt_f, y = "creditability")
# woebin_plot(bins)

# breaks_adj <- woebin_adj(dt_f, y = "creditability", bins = bins)

breaks_adj <- list(
  age.in.years = c(26, 35, 40),
  other.debtors.or.guarantors = c("none", "co-applicant%,%guarantor")
)

bins_adj <- woebin(dt_f, y = "creditability", breaks_list = breaks_adj)

dt_woe_list <- lapply(dt_list, function(x) woebin_ply(x, bins_adj))

m1 <- glm( creditability ~ ., family = binomial(), data = dt_woe_list$train)

# vif(m1, merge_coef = TRUE) # summary(m1)

# Select a formula-based model by AIC (or by LASSO for large dataset)
m_step <- step(m1, direction = "both", trace = FALSE)
m2 <- eval(m_step$call)

# vif(m2, merge_coef = TRUE) # summary(m2)

# Read documentation on handling oversampling (support.sas.com/kb/22/601.html)

# library(data.table)

# p1 <- 0.03 # bad probability in population 
# r1 <- 0.3 # bad probability in sample dataset

# dt_woe <- copy(dt_woe_list$train)[, weight := ifelse(creditability == 1, p1/r1, (1-p1)/(1-r1) )][]

# fmla <- as.formula(paste("creditability ~", paste(names(coef(m2))[-1], collapse = "+")))
# m3 <- glm(fmla, family = binomial(), data = dt_woe, weights = weight)

# First, get probabalistic predictions
pred_list <- lapply(dt_woe_list, function(x) predict(m2, x, type = 'response'))
# Then evaluate model accuracy  
perf <- perf_eva(pred = pred_list, label = label_list)

# Build the card
card <- scorecard(bins_adj, m2)
# Obtain Credit Scores
score_list <- lapply(dt_list, function(x) scorecard_ply(x, card))
# Analyze the PSI
perf_psi(score = score_list, label = label_list)
