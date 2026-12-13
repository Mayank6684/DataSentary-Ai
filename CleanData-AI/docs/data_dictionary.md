# Data dictionary

Phase 1 (metadata tables) is documented in `database_schema.md`.

Per-dataset column dictionaries (inferred types, stats definitions) are produced by the
profiling engine in Phase 2 and stored in `column_profiles.stats`. Dataset-specific
dictionaries (e.g. Online Retail II: InvoiceNo, StockCode, Description, Quantity,
InvoiceDate, UnitPrice, CustomerID, Country) will be added with the retail adapter in
Phase 6 — the generic engine does not assume these columns exist.
