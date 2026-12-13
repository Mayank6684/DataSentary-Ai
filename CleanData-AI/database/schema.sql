-- CleanData AI — PostgreSQL schema (reference; Alembic migrations are authoritative)
-- CREATE DATABASE cleandata_db;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL UNIQUE,
    description TEXT,
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS datasets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID REFERENCES projects(id) ON DELETE SET NULL,
    name VARCHAR(255) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    file_path VARCHAR(1024) NOT NULL,
    file_format VARCHAR(20) NOT NULL,
    file_size_bytes INTEGER,
    row_count INTEGER,
    column_count INTEGER,
    checksum_sha256 VARCHAR(64),
    status VARCHAR(30) NOT NULL DEFAULT 'uploaded',
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_datasets_project_id ON datasets(project_id);
CREATE INDEX IF NOT EXISTS ix_datasets_status ON datasets(status);
CREATE INDEX IF NOT EXISTS ix_datasets_checksum ON datasets(checksum_sha256);

CREATE TABLE IF NOT EXISTS dataset_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    kind VARCHAR(20) NOT NULL DEFAULT 'raw',
    file_path VARCHAR(1024) NOT NULL,
    row_count INTEGER,
    column_count INTEGER,
    quality_score DOUBLE PRECISION,
    checksum_sha256 VARCHAR(64),
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (dataset_id, version_number)
);

CREATE TABLE IF NOT EXISTS column_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    version_id UUID REFERENCES dataset_versions(id) ON DELETE SET NULL,
    column_name VARCHAR(255) NOT NULL,
    inferred_type VARCHAR(50) NOT NULL DEFAULT 'unknown',
    stats JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS quality_issues (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    version_id UUID REFERENCES dataset_versions(id) ON DELETE SET NULL,
    column_name VARCHAR(255),
    issue_type VARCHAR(80) NOT NULL,
    severity VARCHAR(20) NOT NULL DEFAULT 'medium',
    issue_count INTEGER NOT NULL DEFAULT 0,
    description TEXT NOT NULL,
    recommended_correction TEXT,
    sample_record_refs JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(20) NOT NULL DEFAULT 'open',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS validation_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID REFERENCES datasets(id) ON DELETE CASCADE,
    rule_name VARCHAR(255) NOT NULL,
    rule_type VARCHAR(80) NOT NULL,
    column_name VARCHAR(255),
    parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS cleaning_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    source_version_id UUID REFERENCES dataset_versions(id) ON DELETE SET NULL,
    result_version_id UUID REFERENCES dataset_versions(id) ON DELETE SET NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'planned',
    quality_before DOUBLE PRECISION,
    quality_after DOUBLE PRECISION,
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS cleaning_actions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cleaning_run_id UUID NOT NULL REFERENCES cleaning_runs(id) ON DELETE CASCADE,
    action_type VARCHAR(80) NOT NULL,
    column_name VARCHAR(255),
    parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
    affected_rows INTEGER NOT NULL DEFAULT 0,
    approved BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ml_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    version_id UUID REFERENCES dataset_versions(id) ON DELETE SET NULL,
    model_type VARCHAR(50) NOT NULL,
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    model_path VARCHAR(1024),
    anomaly_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS anomaly_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ml_run_id UUID NOT NULL REFERENCES ml_runs(id) ON DELETE CASCADE,
    record_ref VARCHAR(255) NOT NULL,
    anomaly_score DOUBLE PRECISION,
    detection_method VARCHAR(50) NOT NULL,
    features JSONB NOT NULL DEFAULT '{}'::jsonb,
    reason TEXT,
    review_status VARCHAR(30) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
