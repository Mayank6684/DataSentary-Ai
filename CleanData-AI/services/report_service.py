"""Report service (Phase 7): gather real run data and produce export bytes."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy.orm import Session

from core.quality.scorer import score_dataset
from database.models import Dataset
from reports.excel_exporter import export_workbook
from reports.pdf_generator import generate_quality_report_pdf
from services import analytics_service, cleaning_service, dataset_service, ml_service, profiling_service, quality_service


def build_report_data(session: Session, dataset_id: uuid.UUID, version_id: uuid.UUID | None = None) -> dict:
    dataset = session.get(Dataset, dataset_id)
    if dataset is None:
        raise ValueError("Dataset not found.")
    version = None
    if version_id:
        from database.models import DatasetVersion

        version = session.get(DatasetVersion, version_id)
    if version is None:
        version = dataset_service.latest_version(session, dataset_id)
    df, _ = dataset_service.load_version_dataframe(session, version.id) if version else (pd.DataFrame(), {})

    issues = quality_service.load_issues(session, dataset_id, version.id if version else None)
    scores = score_dataset(df) if len(df) else {"score": None, "dimensions": {}, "effective_weights": {}}
    if version is not None and version.quality_score is not None:
        scores = {**scores, "score": version.quality_score}
    summaries = analytics_service.quality_summaries(session, dataset_id)
    before_after = summaries["versions"].to_dict("records") if not summaries["versions"].empty else []
    return {
        "dataset": {
            "id": str(dataset.id), "name": dataset.name, "original_filename": dataset.original_filename,
            "file_format": dataset.file_format, "row_count": dataset.row_count,
            "column_count": dataset.column_count, "created_at": str(dataset.created_at),
        },
        "version": {"id": str(version.id), "number": version.version_number, "kind": version.kind} if version else None,
        "df": df,
        "issues": issues,
        "scores": scores,
        "profiles": profiling_service.load_profiles(session, dataset_id, version.id if version else None),
        "cleaning_runs": cleaning_service.list_runs(session, dataset_id),
        "ml_runs": ml_service.list_runs(session, dataset_id),
        "before_after": before_after,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def cleaned_csv_bytes(report: dict) -> bytes:
    return report["df"].to_csv(index=False).encode("utf-8")


def cleaned_excel_bytes(report: dict) -> bytes:
    return export_workbook({"cleaned_data": report["df"]})


def anomalies_df(session: Session, report: dict) -> pd.DataFrame:
    rows = []
    for run in report["ml_runs"]:
        for a in ml_service.load_anomalies(session, uuid.UUID(run["id"])):
            rows.append({
                "ml_run_id": run["id"], "model": run["model_label"], "record_ref": a["record_ref"],
                "anomaly_score": a["anomaly_score"], "detection_method": a["detection_method"],
                "review_status": a["review_status"], "reason": a["reason"],
                "features": str(a["features"]),
            })
    return pd.DataFrame(rows)


def workbook_bytes(session: Session, report: dict) -> bytes:
    profiles = pd.DataFrame([
        {"column": p["column_name"], "inferred_type": p["inferred_type"],
         "missing": p["stats"].get("missing"), "missing_pct": p["stats"].get("missing_pct"),
         "unique": p["stats"].get("unique")}
        for p in report["profiles"]
    ])
    issues = pd.DataFrame(report["issues"], columns=["column_name", "issue_type", "severity", "issue_count", "description", "recommended_correction", "status"]) if report["issues"] else pd.DataFrame()
    cleaning = pd.DataFrame(report["cleaning_runs"], columns=["id", "created_at", "status", "action_count", "quality_before", "quality_after"]) if report["cleaning_runs"] else pd.DataFrame()
    versions = pd.DataFrame(report["before_after"])
    return export_workbook({
        "cleaned_data": report["df"],
        "quality_issues": issues,
        "column_profiles": profiles,
        "cleaning_history": cleaning,
        "ml_anomalies": anomalies_df(session, report),
        "version_scores": versions,
    })


def pdf_bytes(report: dict) -> bytes:
    return generate_quality_report_pdf(report)
