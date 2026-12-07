// Query: Amount Band        (dimension; sort "Amount Band" by "Band Order")
// 11 bands over the benchmark transaction amount (source amount units; the export has no currency
// field). The last band, 2,500+, is open-ended, so its Upper Bound is null.
fnBandDimension(#"Report Band Definitions"[Amount])
