// Query: Risk Category        (dimension; sort "Risk Category" by "Category Order")
// The established fraud risk categories from src/fraud_inference.py, unchanged:
//   Low         probability < 0.10
//   Moderate    0.10 <= probability < 0.35
//   High        0.35 <= probability < 0.75     (0.35 = saved decision threshold)
//   Very High   probability >= 0.75
// Categories are score groupings, not calibrated financial-loss probabilities. The threshold is read
// from the model metadata, and "Fraud Model Info" fails the refresh unless it is 0.35.
// Colours: design_tokens.json color.data.fraudRiskCategory.
let
    Threshold = #"Fraud Model Info"{0}[Decision Threshold],
    Fmt = (n as number) as text => Number.ToText(n, "0.00", "en-US"),
    Rows = {
        {"low", "Low", 0, 0.10, "probability < " & Fmt(0.10), 1, "#58B483"},
        {"moderate", "Moderate", 0.10, Threshold, Fmt(0.10) & " <= probability < " & Fmt(Threshold), 2, "#CA9740"},
        {"high", "High", Threshold, 0.75, Fmt(Threshold) & " <= probability < " & Fmt(0.75), 3, "#A86018"},
        {"very_high", "Very High", 0.75, 1, "probability >= " & Fmt(0.75), 4, "#8C2626"}
    },
    Result = #table(
        type table [#"Risk Category Key" = text, #"Risk Category" = text, #"Lower Bound" = number,
                    #"Upper Bound" = number, #"Score Rule" = text, #"Category Order" = Int64.Type,
                    #"Category Colour" = text],
        Rows)
in
    Result
