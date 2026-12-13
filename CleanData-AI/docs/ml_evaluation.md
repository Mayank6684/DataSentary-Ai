# ML evaluation

## Detectors
- **Isolation Forest** (`core/ml/detectors.py`): transductive on the selected dataset;
  configurable contamination, n_estimators, random_state. Model persisted via joblib.
- **Local Outlier Factor**: novelty=False (scoring current rows), standardized features;
  configurable n_neighbors, contamination. No persistent model (transductive).
- **Statistical**: IQR fences + robust z-scores (median/1.4826·MAD) per feature;
  a row is flagged if any feature flags it.

## Feature preparation (`core/ml/features.py`)
Identifier-like columns are excluded as predictors, missing numerics are median-imputed
(counts recorded in the run config), constant columns dropped, optional one-hot encoding
for low-cardinality categoricals, optional derived retail `Amount = Quantity × UnitPrice`.

## Evaluation protocol
- **Synthetic labeled data** (`core/ml/evaluation.py`): normal rows ~ N(0,1); anomalies are
  diffuse (random directions at radius 5–8) — a tight anomaly cluster would legitimately
  defeat LOF, which the first generator version demonstrated (F1 0.10) before being fixed.
  Current synthetic results (seed 42, 400 normal + 20 anomalies): Isolation Forest
  F1 0.98, LOF F1 0.98, Statistical F1 0.82.
- **Real data**: no ground-truth labels exist, so no precision/recall/accuracy is claimed.
  Evaluation is manual review (`pending → genuine/suspicious/excluded`); records are never
  deleted or altered by the ML layer.
