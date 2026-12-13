"""Shared constants."""
APP_NAME = "CleanData AI"
SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".parquet"}
SEVERITY_LEVELS = ("low", "medium", "high", "critical")
QUALITY_WEIGHTS = {
    "completeness": 0.30,
    "uniqueness": 0.20,
    "validity": 0.20,
    "type_consistency": 0.15,
    "standardization": 0.15,
}
