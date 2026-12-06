// Query: fnBandDimension        (function; Enable load: OFF)
// Builds a small band dimension from one entry of "Report Band Definitions":
// one row per label in order, plus a final "Not recorded" row for missing values.
(def as record) as table =>
let
    Labels = def[Labels] & {"Not recorded"},
    Built = Table.FromColumns({Labels, List.Numbers(1, List.Count(Labels))}, {def[Band], "Band Order"}),
    Typed = Table.TransformColumnTypes(Built, {{def[Band], type text}, {"Band Order", Int64.Type}})
in
    Typed
