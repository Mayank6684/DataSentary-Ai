# CleanData AI

Intelligent Data Cleaning, Quality Monitoring, ML Anomaly Detection & Business Analytics Platform.

Upload a dataset → automatic profiling → data-quality detection & scoring → review-and-approve
cleaning (originals are never overwritten) → ML anomaly detection → PostgreSQL SQL analytics →
interactive dashboards → PDF/Excel reports with full cleaning lineage.

> Status: **Complete (Phases 1–8)** — ingestion, profiling, quality scoring, review-and-approve
> cleaning with lineage, ML anomaly detection, PostgreSQL SQL analytics, interactive dashboards,
> and PDF/Excel reports. Verified by 60+ automated tests including an end-to-end workflow test.

## Stack
Python 3.12+ · Streamlit · Pandas/NumPy/SciPy · PostgreSQL + SQLAlchemy + Alembic ·
Pandera · Scikit-learn · Plotly · ReportLab/OpenPyXL · Pytest

## Quick start (local)
```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # fill in your PostgreSQL credentials

# create the database (once)
createdb cleandata_db              # or: createdb -h <host> -U <user> cleandata_db

# schema (either path)
alembic upgrade head               # preferred: migrations
# python -c "from config.database import engine; from database.models import create_all; create_all(engine)"

streamlit run app.py
pytest -q
```

Local macOS/Homebrew note: trust/peer auth often uses your OS username with no password —
set `POSTGRES_USER` to that user and leave `POSTGRES_PASSWORD` empty in `.env`.

## Typical workflow
Upload (CSV/Excel/Parquet, previewed first) → automatic profiling → **Quality Analysis**
(issues + 0–100 score) → **Data Cleaning** (build actions, preview impact, approve →
saved as a new version) → **ML Anomaly Detection** (flagged for human review) →
**Analytics Dashboard** (quality charts + SQL retail BI when the dataset is retail-shaped) →
**Reports & Export** (cleaned CSV/Excel, PDF quality report, anomaly & history CSVs).
Cleaning History reproduces any earlier run as a new version.

## Project layout
See `docs/architecture.md`. Raw uploads, staging, and processed data live under
`data/raw`, `data/staging`, `data/processed` (git-ignored); PostgreSQL stores only
metadata + file paths, never file blobs.

## Deployment
1. **Database:** create a managed PostgreSQL (Supabase/Neon) database `cleandata_db`, then run
   `alembic upgrade head` against it (set `DATABASE_URL` first).
2. **Streamlit Community Cloud:** deployed from `github.com/Mayank6684/DataSentary-Ai` —
   New app → repository `Mayank6684/DataSentary-Ai`, branch `main`,
   main file path `CleanData-AI/app.py`. In **Advanced settings → Secrets** add
   `DATABASE_URL = "postgresql://postgres.<project-ref>:<db-password>@aws-1-ap-northeast-1.pooler.supabase.com:5432/postgres"`.
   (Root-level `requirements.txt` + `.streamlit/config.toml` exist because Streamlit Cloud
   looks for them at the repository root.)
3. **Docker:** `docker build -t cleandata-ai .` then
   `docker run -p 8501:8501 --env-file .env cleandata-ai`.
4. **Storage warning:** container/cloud filesystems are often ephemeral — uploads under `data/`
   won't persist across restarts there. For production hosting, swap the filesystem layer in
   `services/dataset_service.py` for object storage (S3/GCS/Supabase Storage); DB paths stay the same.

## Data quality score (project-defined)
`Q = 0.30·Completeness + 0.20·Uniqueness + 0.20·Validity + 0.15·TypeConsistency + 0.15·Standardization`
This is this project's documented methodology, not a universal industry standard.

## Intended datasets (development)
Primary: UCI Online Retail II · Secondary: Olist Brazilian E-Commerce · Performance: NYC Taxi.
The generic engine never hardcodes dataset/column names; retail analytics uses an adapter.

## License / credits
Educational/portfolio project. Respect each dataset's license and the upstream sources above.
