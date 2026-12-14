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

For beginner-friendly explanations and step-by-step usage, see [BEGINNER_GUIDE.md](BEGINNER_GUIDE.md).

## Commands

- Generate data: `python generate_data.py`
- Run pipeline: `python pipeline.py`
- Run pipeline on a workbook: `python pipeline.py --input data\benchmark_100.xlsx`
- Run dashboard: `.\.venv\Scripts\python.exe -m streamlit run app.py`
- Run tests: `python -m pytest -q`
- Measure accuracy: `python measure.py`
- Prepare blind category labels: `python prepare_accuracy_samples.py`
- Score blind labels without AI: `python evaluate_categorisation.py`
- Score rules vs. AI: `python evaluate_categorisation.py --with-llm --threshold 0.80`
- Prepare a 100-row timing workbook: `python prepare_benchmark_sample.py`
- Record a timing comparison: `python benchmark.py --batch-id <id> --manual-rows 100 --manual-seconds <seconds> --review-seconds <seconds>`

## Project Map

- `generate_data.py` - seeded messy workbook and ground truth
- `clean.py` - flexible column matching, validation, and cleaning
- `categorise.py` - deterministic vendor and description rules
- `llm_categorise.py` - optional OpenAI-compatible fallback for low-confidence upload categories
- `anomalies.py` - explainable anomaly rules
- `pipeline.py` - SQLite ETL and orchestration
- `app.py` - Streamlit dashboard, session-only upload flow, and review queue
- `expense_tracker.sqlite` - synthetic sample data used by the dashboard
- `.streamlit/config.toml` - the Streamlit visual theme
- `assets/hero_illustration.jpg` - the dashboard landing-page illustration
- `session_upload.py` - validates and processes uploads in memory without saving them to SQLite
- `custom_checks.py` - validates and applies declarative user-defined upload checks
- `chart_config.py` - validates custom chart fields and aggregation choices
- `review.py` - approval and audit service
- `prepare_accuracy_samples.py` / `evaluate_categorisation.py` - blinded labeling templates and paired rules/LLM metrics
- `prepare_benchmark_sample.py` / `benchmark.py` - repeatable 100-row timing sample and review-inclusive comparison
- `BEGINNER_GUIDE.md` - setup, dashboard, upload, and beginner explanations
- `tests/` - focused automated checks for cleaning, upload processing, and custom rules
- `sql/` - reusable business-analysis queries

## Data and Statuses

Raw JSON is retained in SQLite. Expense statuses are `cleaned`, `auto_approved`, `needs_review`, `approved`, or `rejected`. A ground-truth file is used only for later measurement; it is not passed to categorisation.

## Results

Run `python measure.py` after the pipeline to create:

- `reports/metrics.json`
- `reports/confusion_matrix.csv`
- `reports/classification_report.csv`

Synthetic data makes accuracy results easy to measure but does not represent real-world enterprise performance.

## Optional AI categorisation and evaluation

The upload dashboard's **Use AI** option is off by default. When explicitly enabled, it sends only unique low-confidence vendor names and descriptions to the configured third-party provider; uploaded files otherwise remain session-only. Do not send confidential or personally identifying expense data. Set a provider spending limit before testing.

To configure local Streamlit secrets, create `.streamlit/secrets.toml` and add your `LLM_API_KEY` and `LLM_MODEL`; `LLM_BASE_URL` is optional for OpenAI-compatible endpoints. Never commit this file or a real key. Before AI categorisation, the app copies these secret values into its runtime environment. For Streamlit Community Cloud, add the same settings in the app's **Secrets** configuration. No key is required when AI is off.

To evaluate without looking at predictions, run `python prepare_accuracy_samples.py`, then fill in `manual_category` in both generated CSVs using the eight documented categories. The files are a separate calibration sample (40 rows) and held-out evaluation sample (160 rows); keep them separate. `python evaluate_categorisation.py` scores rules only. The `--with-llm` option sends vendor/description pairs with rule confidence below 0.95 from both samples to the provider (never the manual labels), generates a calibration threshold curve, and compares rules with rules-plus-LLM on the held-out rows at the selected threshold. This step makes live API calls and may incur charges. Do not report accuracy until the labels are complete and the evaluation has run.

## Fair timing comparison

Run `python prepare_benchmark_sample.py` to create the same fixed 100-row synthetic workbook for both workflows. Time the manual cleaning, categorisation, and checking of those rows. Then run `python pipeline.py --input data\benchmark_100.xlsx`, note its printed batch ID, and measure the human review time for that automated run. Use those measured values with `benchmark.py`. It rejects row-count mismatches and includes both pipeline and review time; the result applies only to that measured sample.
