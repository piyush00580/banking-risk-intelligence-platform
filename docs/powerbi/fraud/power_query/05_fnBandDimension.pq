// Query: fnBandDimension        (function; Enable load: OFF)
// Builds a band dimension from one entry of "Report Band Definitions": one row per label in order,
// with the band's lower and upper bound. The last band's upper bound is def[Top] (null = open-ended).
(def as record) as table =>
let
    Labels = def[Labels],
    Rows = List.Transform(List.Positions(Labels), (i) =>
        {Labels{i}, i + 1,
         if i = 0 then 0 else def[Edges]{i - 1},
         if i = List.Count(def[Edges]) then def[Top] else def[Edges]{i}}),
    Result = #table(
        type table [Band = text, #"Band Order" = Int64.Type, #"Lower Bound" = number, #"Upper Bound" = nullable number],
        Rows),
    Named = Table.RenameColumns(Result, {{"Band", def[Band]}})
in
    Named
