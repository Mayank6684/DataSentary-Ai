"""Phase 5 ML tests: features, detectors on synthetic labels, evaluation, persistence."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.ml.detectors import DetectorError, run_detector  # noqa: E402
from core.ml.evaluation import evaluate_predictions, generate_synthetic_dataset  # noqa: E402
from core.ml.features import (  # noqa: E402
    FeatureError,
    candidate_numeric_features,
    derive_retail_features,
    prepare_features,
)


def test_candidate_features_exclude_identifiers():
    df = pd.DataFrame({"customer_id": [1, 2, 3], "amount": [1.0, 2.0, 3.0], "note": ["a", "b", "c"]})
    assert candidate_numeric_features(df) == ["amount"]


def test_prepare_features_imputes_drops_constant_and_identifier():
    df = pd.DataFrame(
        {
            "customer_id": [1, 2, 3, 4],
            "amount": [10.0, None, 30.0, 40.0],
            "const": [7, 7, 7, 7],
            "qty": [1, 2, 3, 4],
        }
    )
    X, meta = prepare_features(df, ["customer_id", "amount", "const", "qty"])
    assert list(X.columns) == ["amount", "qty"]
    assert X["amount"].tolist()[1] == 30.0  # median imputed
    assert meta["imputed_missing"]["amount"] == 1
    assert "identifier" in meta["dropped"]["customer_id"]
    assert meta["dropped"]["const"] == "constant column"


def test_prepare_features_categorical_encoding_optional():
    df = pd.DataFrame({"x": [1.0, 2.0, 3.0, 4.0], "country": ["UK", "US", "UK", "FR"]})
    with pytest.raises(FeatureError):
        prepare_features(df, ["country"])  # not numeric, encoding off
    X, meta = prepare_features(df, ["country"], include_categorical=True)
    assert set(X.columns) == {"country_FR", "country_UK", "country_US"}
    assert meta["encoded"] == ["country"]


def test_derive_retail_amount():
    df = pd.DataFrame({"Quantity": [2, 3], "UnitPrice": [9.99, 1.5]})
    out, added = derive_retail_features(df)
    assert added == ["Amount"]
    assert out["Amount"].tolist() == pytest.approx([19.98, 4.5])
    assert "Amount" not in df.columns  # input untouched


def test_evaluate_predictions_hand_computed():
    y_true = np.array([True, True, False, False, False])
    y_pred = np.array([True, False, True, False, False])  # TP=1 FN=1 FP=1 TN=2
    m = evaluate_predictions(y_true, y_pred)
    assert m["precision"] == 0.5 and m["recall"] == 0.5 and m["f1"] == 0.5
    assert m["confusion_matrix"] == {"true_negative": 2, "false_positive": 1, "false_negative": 1, "true_positive": 1}


@pytest.mark.parametrize("model_type,cfg,min_f1", [
    ("isolation_forest", {"contamination": 0.05}, 0.6),
    ("lof", {"contamination": 0.05, "n_neighbors": 20}, 0.6),
    ("statistical", {}, 0.6),
])
def test_detectors_on_synthetic_known_labels(model_type, cfg, min_f1):
    X, y = generate_synthetic_dataset(n_normal=400, n_anomalies=20, seed=42)
    mask, scores, reasons, _ = run_detector(model_type, X, cfg)
    assert len(mask) == len(y)
    metrics = evaluate_predictions(y, mask)
    assert metrics["f1"] >= min_f1, (model_type, metrics)
    # every flagged row carries an explainable reason
    assert all(reasons[i] for i in np.flatnonzero(mask))


def test_detector_input_validation():
    X, _ = generate_synthetic_dataset(n_normal=5, n_anomalies=1)
    with pytest.raises(DetectorError):
        run_detector("isolation_forest", X, {"contamination": 0.05})  # <10 rows
    X2, _ = generate_synthetic_dataset()
    with pytest.raises(DetectorError):
        run_detector("isolation_forest", X2, {"contamination": 0.9})
    with pytest.raises(DetectorError):
        run_detector("lof", X2, {"n_neighbors": 99999})
    with pytest.raises(DetectorError):
        run_detector("nope", X2, {})


def test_persistence_review_and_model_file():
    from config.database import check_database, session_scope
    from core.ingestion.loader import load_dataframe
    from services import dataset_service, ml_service

    if not check_database()["ok"]:
        pytest.skip("PostgreSQL unavailable")
    rng = np.random.default_rng(7)
    lines = ["customer_id,f1,f2"]
    for i in range(60):
        lines.append(f"{1000 + i},{rng.normal():.3f},{rng.normal():.3f}")
    lines.append("9999,12.0,-11.0")  # planted anomaly
    csv = ("\n".join(lines) + "\n").encode()
    df, meta = load_dataframe(csv, "ml.csv")
    raw = dataset_service.save_raw_upload(csv, "ml.csv")
    dataset_id, model_path = None, None
    try:
        with session_scope() as s:
            ds = dataset_service.register_dataset(
                s, name="phase5-test", original_filename="ml.csv", file_format="csv",
                raw_info=raw, df=df, ingest_meta=meta,
            )
            dataset_id = ds.id
            ver = dataset_service.latest_version(s, dataset_id)
            outcome = ml_service.run_detection(
                s, dataset_id, ver.id, df, "isolation_forest", ["customer_id", "f1", "f2"],
                config={"contamination": 0.05, "n_estimators": 100},
            )
            run = outcome["run"]
            model_path = run.model_path
            assert run.anomaly_count == len(outcome["anomalies"]) >= 1
            # identifier excluded from the fitted features
            assert "customer_id" not in outcome["feature_meta"]["feature_names"]
            assert "identifier" in outcome["feature_meta"]["dropped"]["customer_id"]
            assert Path(dataset_id_as_path(model_path)).exists() if model_path else False
            saved = ml_service.load_anomalies(s, run.id)
            assert len(saved) == run.anomaly_count
            first = saved[0]
            assert first["features"] and first["reason"]
            updated = ml_service.set_review_status(s, uuid_from(first["id"]), "genuine")
            assert updated.review_status == "genuine"
            with pytest.raises(ValueError):
                ml_service.set_review_status(s, uuid_from(first["id"]), "bogus")
            runs = ml_service.list_runs(s, dataset_id)
            assert len(runs) == 1 and runs[0]["model_type"] == "isolation_forest"
    finally:
        if model_path:
            Path(dataset_id_as_path(model_path)).unlink(missing_ok=True)
        if dataset_id is not None:
            from sqlalchemy import delete

            from database.models import Dataset

            with session_scope() as s:
                s.execute(delete(Dataset).where(Dataset.id == dataset_id))
                s.commit()
            import shutil

            from config.settings import settings

            shutil.rmtree(settings.raw_dir / str(dataset_id), ignore_errors=True)
            shutil.rmtree(settings.staging_dir / str(dataset_id), ignore_errors=True)


def uuid_from(s):
    import uuid

    return uuid.UUID(s)


def dataset_id_as_path(p):
    from config.settings import PROJECT_ROOT

    return str(PROJECT_ROOT / p)
