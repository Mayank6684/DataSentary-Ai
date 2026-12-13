# Database schema

Database: `cleandata_db` (PostgreSQL). Authoritative definition: `database/models.py`;
reference DDL: `database/schema.sql`; migrations: `database/migrations/` (Alembic).

| Table | Purpose |
|---|---|
| projects | Logical grouping; datasets belong to a project |
| datasets | One uploaded dataset: raw path, format, size, rows/cols, checksum, status |
| dataset_versions | Immutable versions (raw/cleaned) with path, counts, quality score |
| column_profiles | Per-column inferred type + stats JSONB |
| quality_issues | Detected issues: type, severity, count, description, recommendation |
| validation_rules | Configurable business/validation rules |
| cleaning_runs | One cleaning execution: before/after quality, full reproducible config |
| cleaning_actions | Per-action log: type, column, parameters, affected rows, approval |
| ml_runs | Anomaly runs: model type, config, metrics, model path, anomaly count |
| anomaly_records | Flagged records: score, method, features, review status |

All tables: UUID PKs, `created_at`/`updated_at`, FK indexes, JSONB for flexible config.
Dataset deletion cascades to versions/profiles/issues/runs (DB `ON DELETE CASCADE`);
deleting a project sets `datasets.project_id` to NULL at the DB level (ORM cascade differs —
delete datasets explicitly first).
