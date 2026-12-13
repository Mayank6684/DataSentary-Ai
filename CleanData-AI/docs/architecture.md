# Architecture

Modular monolith: Streamlit frontend → services/orchestration → core engines
(ingestion, profiling, quality, cleaning, ml, analytics) → PostgreSQL (metadata +
analytical tables) + filesystem storage (`data/raw`, `data/staging`, `data/processed`,
`data/models`, `data/reports`).

Invariants:
- Raw uploads are never modified; cleaning creates a new `dataset_versions` row + file.
- No silent deletion/imputation: transformations are proposed, approved, logged
  (`cleaning_runs`/`cleaning_actions`) with parameters and affected-row counts.
- ML anomalies are flagged for review, never auto-deleted.
- PostgreSQL stores file paths/metadata only — never blobs.
- Generic engines take any compatible dataset; Online Retail II specifics live in an
  analytics adapter, not the cleaning engine.

Phase 1 delivers: config, models, Alembic, CRUD/health, Streamlit shell (11 pages).
Later phases fill `core/`, `services/`, `visualizations/`, `reports/` per the master plan.

## Delivered (Phases 1–8)
Ingestion (CSV/Excel/Parquet, encoding/delimiter, safe raw storage) · Profiling engine ·
Quality detector + 0–100 scorer (weights renormalized over applicable dimensions) ·
Cleaning engine with preview/approve, versioning, and reproducible runs ·
ML (Isolation Forest / LOF / statistical, synthetic-label evaluation, human review) ·
SQL analytics (per-version analytic tables, retail adapter, CTE/window/CASE queries,
parameterized values + quoted identifiers) · Dashboards (quality + retail BI) ·
Reports (PDF via ReportLab, Excel workbooks) · E2E workflow test.
