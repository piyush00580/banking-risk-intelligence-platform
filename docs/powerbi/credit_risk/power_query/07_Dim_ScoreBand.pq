// Query: Score Band        (dimension; sort "Score Band" by "Band Order")
// 20 bands of width 0.05 over the predicted default probability. "Tier of Band" is an
// attribute (not a relationship): because 0.15 and the saved threshold are band edges, each
// band belongs to exactly one tier. Used to colour the score histogram.
let
    Def = #"Report Band Definitions"[Score],
    Threshold = #"Credit Model Info"{0}[Decision Threshold],
    Rows = List.Transform(List.Positions(Def[Labels]), (i) =>
        let
            lower = if i = 0 then 0 else Def[Edges]{i - 1},
            upper = if i = List.Count(Def[Edges]) then 1 else Def[Edges]{i}
        in
            {Def[Labels]{i}, i + 1, lower, upper,
             if lower < 0.15 then "Tier 1 (Prime)" else if lower < Threshold then "Tier 2 (Moderate)" else "Tier 3 (High Default Risk)"}),
    Result = #table(
        type table [#"Score Band" = text, #"Band Order" = Int64.Type, #"Lower Bound" = number,
                    #"Upper Bound" = number, #"Tier of Band" = text],
        Rows)
in
    Result
