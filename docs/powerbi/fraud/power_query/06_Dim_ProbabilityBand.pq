// Query: Probability Band        (dimension; sort "Probability Band" by "Band Order")
// 10 bands over the fraud probability. They are deliberately unequal in width: the scores are
// concentrated near 0, and the edges 0.10, 0.35 and 0.75 are the risk-category boundaries, so each
// band belongs to exactly one category. "Risk Category of Band" is an attribute (not a
// relationship) used to colour the distribution chart.
let
    Base = fnBandDimension(#"Report Band Definitions"[Probability]),
    Threshold = #"Fraud Model Info"{0}[Decision Threshold],
    WithCategory = Table.AddColumn(Base, "Risk Category of Band", each
        if [Lower Bound] < 0.10 then "Low"
        else if [Lower Bound] < Threshold then "Moderate"
        else if [Lower Bound] < 0.75 then "High"
        else "Very High", type text)
in
    WithCategory
