# Expense Tracker Automator

Expense/Lens is a polished, explainable expense-review workspace built with Python and Streamlit. It can explore the included synthetic sample or turn an uploaded CSV/Excel file into a dataset-aware dashboard with configurable checks, tailored charts, and a human review queue.

> **Synthetic-data notice:** All company names, employees and expense data in this project are made up.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe generate_data.py
.\.venv\Scripts\python.exe pipeline.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

For beginner-friendly explanations and step-by-step usage, see [BEGINNER_GUIDE.md](BEGINNER_GUIDE.md). For GitHub publishing and Streamlit Community Cloud deployment, see [ins.md](ins.md).

## Commands

- Generate data: `python generate_data.py`
- Run pipeline: `python pipeline.py`
- Run dashboard: `.\.venv\Scripts\python.exe -m streamlit run app.py`
- Run tests: `python -m pytest -q`
- Measure accuracy: `python measure.py`
- Record a 100-row timing benchmark: `python benchmark.py --manual-seconds 900`

## Project Map

- `ROADMAP.md` - build plan and acceptance criteria
- `generate_data.py` - seeded messy workbook and ground truth
- `clean.py` - flexible column matching, validation, and cleaning
- `categorise.py` - deterministic vendor and description rules
- `anomalies.py` - explainable anomaly rules
- `pipeline.py` - SQLite ETL and orchestration
- `app.py` - Streamlit dashboard, session-only upload flow, and review queue
- `expense_tracker.sqlite` - synthetic sample data used by the dashboard
- `.streamlit/config.toml` - the Streamlit visual theme
- `session_upload.py` - validates and processes uploads in memory without saving them to SQLite
- `custom_checks.py` - validates and applies declarative user-defined upload checks
- `chart_config.py` - validates custom chart fields and aggregation choices
- `review.py` - approval and audit service
- `RunExpenseCheck.bas` - Excel VBA entry point
- `USER_GUIDE.md` - operator guide
- `BEGINNER_GUIDE.md` - setup, dashboard, upload, and beginner explanations
- `ins.md` - GitHub push checklist and Streamlit deployment walkthrough
- `sql/` - reusable business-analysis queries

## Data and Statuses

Raw JSON is retained in SQLite. Expense statuses are `cleaned`, `auto_approved`, `needs_review`, `approved`, or `rejected`. A ground-truth file is used only for later measurement; it is not passed to categorisation.

## Results

Run `python measure.py` after the pipeline to create:

- `reports/metrics.json`
- `reports/confusion_matrix.csv`
- `reports/classification_report.csv`

Synthetic data makes accuracy results easy to measure but does not represent real-world enterprise performance.
