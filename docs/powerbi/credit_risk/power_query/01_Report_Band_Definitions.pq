// Query: Report Band Definitions        (right-click > Enable load: OFF)
//
// Single source of every report band. A value's band is Labels{n}, where n is the number of
// Edges that are <= value, so each band is [previous edge, next edge). Missing values map to
// "Not recorded" (never to a band and never to zero).
//
// src/build_powerbi_credit_reference.py (BANDS) declares the same edges and labels, and
// tests/test_powerbi_credit_dashboard.py fails if the two ever differ.
// Income and age bands match the Phase 9.1 SQL view vw_credit_risk_by_customer_segment.
// Score bands are 0.05 wide, so the tier edges 0.15 and 0.45 are band edges and every score
// band lies inside exactly one risk tier.
[
    Income = [Column = "Annual Income", Band = "Income Band",
        Edges = {25000, 50000, 100000},
        Labels = {"Under 25k", "25k-<50k", "50k-<100k", "100k+"}],
    Age = [Column = "Applicant Age", Band = "Age Band",
        Edges = {25, 35, 45, 55},
        Labels = {"Under 25", "25-34", "35-44", "45-54", "55+"}],
    Employment = [Column = "Employment Length (Years)", Band = "Employment Band",
        Edges = {1, 3, 6, 10},
        Labels = {"Under 1 year", "1-2 years", "3-5 years", "6-9 years", "10+ years"}],
    LoanAmount = [Column = "Loan Amount", Band = "Loan Amount Band",
        Edges = {5000, 10000, 15000, 20000},
        Labels = {"Under 5k", "5k-<10k", "10k-<15k", "15k-<20k", "20k+"}],
    LoanToIncome = [Column = "Loan-to-Income Ratio", Band = "Loan-to-Income Band",
        Edges = {0.10, 0.20, 0.30, 0.40},
        Labels = {"Under 10%", "10%-<20%", "20%-<30%", "30%-<40%", "40%+"}],
    InterestRate = [Column = "Interest Rate (%)", Band = "Interest Rate Band",
        Edges = {8, 11, 14, 17},
        Labels = {"Under 8%", "8%-<11%", "11%-<14%", "14%-<17%", "17%+"}],
    Score = [Column = "Predicted Default Probability", Band = "Score Band",
        Edges = {0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50,
                 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95},
        Labels = {"0.00-0.05", "0.05-0.10", "0.10-0.15", "0.15-0.20", "0.20-0.25",
                  "0.25-0.30", "0.30-0.35", "0.35-0.40", "0.40-0.45", "0.45-0.50",
                  "0.50-0.55", "0.55-0.60", "0.60-0.65", "0.65-0.70", "0.70-0.75",
                  "0.75-0.80", "0.80-0.85", "0.85-0.90", "0.90-0.95", "0.95-1.00"}]
]
