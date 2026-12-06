// Query: Risk Tier        (dimension; sort "Risk Tier" and "Tier Short Name" by "Tier Order")
// The established tier rules, unchanged:
//   Tier 1 (Prime)              score < 0.15
//   Tier 2 (Moderate)           0.15 <= score < 0.45
//   Tier 3 (High Default Risk)  score >= 0.45   (0.45 = saved decision threshold)
// Tier 1's upper bound is the engine rule in src/risk_intelligence_engine.py; the threshold is
// read from the model metadata (and "Credit Model Info" fails the refresh unless it is 0.45).
let
    Threshold = #"Credit Model Info"{0}[Decision Threshold],
    Tier1Upper = 0.15,
    Fmt = (n as number) as text => Number.ToText(n, "0.00", "en-US"),
    Rows = {
        {"Tier 1 (Prime)", "Tier 1", "Prime", 0, Tier1Upper, "score < " & Fmt(Tier1Upper), 1, "#58B483"},
        {"Tier 2 (Moderate)", "Tier 2", "Moderate", Tier1Upper, Threshold, Fmt(Tier1Upper) & " <= score < " & Fmt(Threshold), 2, "#B26F19"},
        {"Tier 3 (High Default Risk)", "Tier 3", "High default risk", Threshold, 1, "score >= " & Fmt(Threshold), 3, "#96372F"}
    },
    Result = #table(
        type table [#"Risk Tier" = text, #"Tier Short Name" = text, #"Tier Descriptor" = text,
                    #"Lower Bound" = number, #"Upper Bound" = number, #"Score Rule" = text,
                    #"Tier Order" = Int64.Type, #"Tier Colour" = text],
        Rows)
in
    Result
