// Query: Report Band Definitions        (right-click > Enable load: OFF)
//
// Single source of the two report bands. A value's band is Labels{n}, where n is the number of
// Edges that are <= value, so each band is [previous edge, next edge). Top is the upper bound of
// the last band (null = open-ended). The fraud export has no missing scores or amounts; the fact
// query fails the refresh if one ever appears, so there is no "Not recorded" band.
//
// src/build_powerbi_fraud_reference.py (BANDS) declares the same edges and labels, and
// tests/test_powerbi_fraud_dashboard.py fails if the two ever differ. The edges are the bins
// already used by the Phase 9.4 fraud workspace. Probability edges include 0.10, 0.35 and 0.75,
// so every probability band lies inside exactly one risk category.
[
    Probability = [Column = "Fraud Probability", Band = "Probability Band", Top = 1,
        Edges = {0.001, 0.01, 0.05, 0.10, 0.20, 0.35, 0.50, 0.75, 0.90},
        Labels = {"0.000-<0.001", "0.001-<0.01", "0.01-<0.05", "0.05-<0.10", "0.10-<0.20",
                  "0.20-<0.35", "0.35-<0.50", "0.50-<0.75", "0.75-<0.90", "0.90-1.00"}],
    Amount = [Column = "Transaction Amount", Band = "Amount Band", Top = null,
        Edges = {1, 5, 10, 25, 50, 100, 250, 500, 1000, 2500},
        Labels = {"Under 1", "1-<5", "5-<10", "10-<25", "25-<50", "50-<100", "100-<250",
                  "250-<500", "500-<1,000", "1,000-<2,500", "2,500+"}]
]
