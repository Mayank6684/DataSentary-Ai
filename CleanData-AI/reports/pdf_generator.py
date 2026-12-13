"""PDF quality report generation with ReportLab (Phase 7). Returns bytes."""
from __future__ import annotations

import io
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _table(data: list[list[str]], widths=None):
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f1f38")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def generate_quality_report_pdf(report: dict) -> bytes:
    """report keys: dataset{name,id,...}, scores{score,dimensions}, issues[], cleaning_runs[],
    ml_runs[], versions[], generated_at. All values come from real runs."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.8 * cm, bottomMargin=1.8 * cm,
                            title=f"CleanData AI Quality Report — {report['dataset'].get('name', 'dataset')}")
    styles = getSampleStyleSheet()
    story = []
    ds = report["dataset"]
    story.append(Paragraph("CleanData AI — Data Quality Report", styles["Title"]))
    story.append(Paragraph(
        f"Generated {report.get('generated_at') or datetime.now(timezone.utc).isoformat()} · "
        "Quality methodology: Q = 0.30C + 0.20U + 0.20V + 0.15T + 0.15S (project-defined).",
        styles["Normal"]))
    story.append(Spacer(1, 12))

    before_after = report.get("before_after") or []
    orig_rows = before_after[0]["row_count"] if before_after else ds.get("row_count")
    clean_rows = before_after[-1]["row_count"] if before_after else ds.get("row_count")
    story.append(Paragraph("Dataset", styles["Heading2"]))
    story.append(_table([
        ["Field", "Value"],
        ["Dataset", str(ds.get("name"))],
        ["Dataset ID", str(ds.get("id"))],
        ["Original file", str(ds.get("original_filename"))],
        ["Format", str(ds.get("file_format"))],
        ["Original rows", str(orig_rows)],
        ["Latest version rows", str(clean_rows)],
        ["Versions", ", ".join(f"v{v['version_number']}" for v in before_after) or "—"],
    ], widths=[4.5 * cm, 11 * cm]))
    story.append(Spacer(1, 12))

    scores = report.get("scores") or {}
    story.append(Paragraph("Quality score", styles["Heading2"]))
    rows = [["Dimension", "Score", "Effective weight", "Explanation"]]
    for name, d in (scores.get("dimensions") or {}).items():
        rows.append([name, str(d.get("score")), str((scores.get("effective_weights") or {}).get(name, "n/a (excluded)")),
                     str(d.get("explanation"))])
    story.append(_table(rows, widths=[3.2 * cm, 1.8 * cm, 3.2 * cm, 7.3 * cm]))
    story.append(Paragraph(f"<b>Overall score: {scores.get('score', 'n/a')}</b>", styles["Normal"]))
    story.append(Spacer(1, 12))

    story.append(Paragraph("Issues detected (latest version)", styles["Heading2"]))
    issue_rows = [["Severity", "Type", "Column", "Count", "Description"]]
    for i in (report.get("issues") or [])[:60]:
        issue_rows.append([str(i.get("severity")), str(i.get("issue_type")), str(i.get("column_name") or "—"),
                           str(i.get("issue_count")), str(i.get("description"))[:160]])
    if len(issue_rows) == 1:
        issue_rows.append(["—", "No open issues recorded", "—", "0", "—"])
    story.append(_table(issue_rows, widths=[1.8 * cm, 3.4 * cm, 2.6 * cm, 1.4 * cm, 6.4 * cm]))
    story.append(Spacer(1, 12))

    story.append(Paragraph("Cleaning operations", styles["Heading2"]))
    run_rows = [["Run (UTC)", "Actions", "Quality before", "Quality after"]]
    for r in (report.get("cleaning_runs") or []):
        run_rows.append([str(r.get("created_at"))[:19], str(r.get("action_count")),
                         str(r.get("quality_before")), str(r.get("quality_after"))])
    if len(run_rows) == 1:
        run_rows.append(["No cleaning runs yet", "0", "—", "—"])
    story.append(_table(run_rows, widths=[4.5 * cm, 2.5 * cm, 4 * cm, 4 * cm]))
    story.append(Spacer(1, 12))

    story.append(Paragraph("ML anomaly detection", styles["Heading2"]))
    ml_rows = [["Run (UTC)", "Model", "Anomalies flagged"]]
    for r in (report.get("ml_runs") or []):
        ml_rows.append([str(r.get("created_at"))[:19], str(r.get("model_label") or r.get("model_type")), str(r.get("anomaly_count"))])
    if len(ml_rows) == 1:
        ml_rows.append(["No ML runs yet", "—", "0"])
    story.append(_table(ml_rows, widths=[5 * cm, 6 * cm, 4.5 * cm]))
    story.append(Spacer(1, 12))
    story.append(Paragraph(
        "Anomalies are flagged for human review and are never automatically deleted. "
        "Original uploaded files are preserved untouched; cleaning creates new versions.",
        styles["Normal"]))
    doc.build(story)
    return buf.getvalue()
