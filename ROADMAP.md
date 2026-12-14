# Expense Tracker Automator Roadmap

## Goal

Build a working end-to-end expense automation pipeline that imports messy Excel data, cleans and validates it, categorises transactions, detects anomalies, routes uncertain cases to a reviewer, and reports accuracy and time savings.

All company names and expense data are made up. This is a synthetic demonstration project.

## Milestones

- [ ] 1. Synthetic dataset and ground truth
- [ ] 2. Cleaning and SQLite storage
- [ ] 3. Categorisation and anomaly detection
- [ ] 4. Streamlit dashboard and review queue
- [ ] 5. Excel VBA control and user guide
- [ ] 6. Accuracy, timing, SQL, and documentation

## 14-Day Build Plan

| Phase | Work | Exit criteria |
| --- | --- | --- |
| Days 1-2 | Seeded Faker dataset, messy workbook, ground truth | `data/messy_expenses.xlsx` and `data/ground_truth.csv` exist |
| Days 3-4 | Excel loading, cleaning, Pydantic validation, deduplication | Clean rows load into SQLite with raw JSON preserved |
| Days 5-6 | Vendor rules, categoriser, confidence routing, anomaly rules | Every valid row has a status and every anomaly has a rule code |
| Days 7-8 | Streamlit KPIs, charts, review queue, approval audit | Approvals and overrides update the database |
| Day 9 | VBA button, control workbook instructions, user guide | A second person can run it with the guide |
| Days 10-11 | Accuracy and benchmark tests | Metrics and timing results are reproducible |
| Days 12-14 | SQL analysis, README, demo, optional Power BI | Project is ready to demonstrate and share |

## Build Order

1. `generate_data.py`
2. `clean.py`
3. `categorise.py`
4. `anomalies.py`
5. `pipeline.py`
6. `app.py`
7. `Tracker.xlsm`
8. tests, SQL reports, README, and demo

## Acceptance Checklist

- No API key or real company data is committed.
- Raw workbook rows remain unchanged in SQLite.
- Missing or malformed essential expense values are rejected with clear errors; upload headers can use common aliases.
- Amounts, dates, vendors, and duplicates are cleaned deterministically.
- Category results include confidence and a short reason.
- Low-confidence and anomaly rows enter `needs_review`.
- Review decisions are recorded with reviewer name, timestamp, and comment.
- The dashboard exposes totals, trends, categories, vendors, and open flags.
- Accuracy and timing reports use held-out or clearly documented synthetic samples.
- The README states that all company data is made up.

## Command Sequence

```powershell
python -m pip install -r requirements.txt
python generate_data.py
python pipeline.py
streamlit run app.py
pytest
```

## Proposed Next Phase: Upload Your Own Dataset

**Purpose:** Let a user choose a CSV or Excel expense file in the dashboard, process it, and view that file's results in the existing dashboard and review queue instead of relying only on the bundled sample.

The session-only upload flow is implemented in the local Streamlit app. Hosted deployment has not started.

### Preferences So Far

- Prefer the simplest practical deployment.
- Session-only isolation is sufficient; no named-account sign-in is required. Each visitor's active browser session must be isolated from others.
- Uploaded data is temporary: after a browser refresh, return to the bundled sample dashboard rather than restoring the upload.
- Keep uploaded data out of the shared SQLite database and persistent files; process it in session memory and clear the session's uploaded view on refresh/expiry.

### Suggested Work

1. [ ] Evaluate the simplest deployment option that supports isolated user sessions; Streamlit Community Cloud is a candidate, but confirm its sharing/access configuration before using real data.
2. [x] Add a file-upload area to the Streamlit app for `.csv` and `.xlsx` files.
3. [x] Show the selected filename, a preview, and detected column matches before processing.
4. [x] Validate file type, amount mapping, and readable content; show clear errors without crashing the dashboard.
5. [x] Add an explicit **Process dataset** action so selecting a file alone does not start a run.
6. [x] Process the uploaded file directly, without replacing `data/messy_expenses.xlsx` or `data/ground_truth.csv`.
7. [x] Keep uploaded rows and review decisions in the active Streamlit session only; do not write uploads to the shared SQLite database, logs, or persistent files.
8. [x] Return to the bundled sample view after a browser refresh or session expiry; do not restore uploaded content from persistent storage.
9. [x] Show a run summary with rows received, processed, and rejected.
10. [x] Add focused tests for valid CSV/Excel uploads, missing columns, and independent upload results.
11. [x] Update the beginner guide and operator guide with upload instructions and file-handling notes.

### Acceptance Criteria

- A user can upload either a supported CSV or Excel file through the dashboard.
- The app detects common header aliases, allows manual column matching, and displays an understandable preview and validation errors.
- Only an amount field is essential; absent optional fields receive safe defaults.
- Processing an upload does not overwrite the bundled sample or its ground-truth file.
- Each upload is kept separate in its user's active session; the dashboard, flags, review queue, and export show only that upload.
- The user can download the processed results for the active upload.
- The upload summary reports received, processed, and rejected row counts.
- One user's uploaded rows and review actions are not visible in another user's session.
- Uploaded rows are not retained after the session ends or the user refreshes into a new session.
- Existing command-line use and the bundled sample workflow continue to work.
- The guides explain supported columns, rejected-row reporting, and where uploaded data is stored.

## Completed Phase: Explainable and Selectable Upload Checks

The upload flow now lets users choose the confidence threshold and which anomaly checks to apply. The selected settings stay with the active upload session only.

- [x] Add upload-time controls for confidence, duplicate, high-amount, near-approval-limit, weekend, and missing-receipt checks.
- [x] Let users configure the approval limit, standard-deviation limit, and missing-receipt amount threshold.
- [x] Record a plain-language explanation and evidence for each matched anomaly rule.
- [x] Explain low-confidence and anomaly triggers on each review-queue row.
- [x] Show a review-queue breakdown by confidence-only, anomaly-only, both, and individual rule.
- [x] Summarise processing errors for rows rejected during upload.
- [x] Add tests for rule selection, custom thresholds, overlapping review reasons, and explanation text.
- [x] Update the operator and beginner guides.

### Acceptance Criteria

- Every uploaded row in the review queue shows the exact trigger or triggers and why they applied.
- Users can turn individual anomaly checks on or off before processing an upload.
- Changing a confidence threshold or rule parameter changes the decisions for that upload.
- Review counts distinguish confidence-only, anomaly-only, and overlapping triggers without double-counting rows.
- Upload rules and uploaded data remain session-only and do not alter the bundled sample workflow.

### Decisions to Review Before Implementation

- **Where should the app run?** Prefer a simple deployment; evaluate Streamlit Community Cloud or another lightweight host and verify access controls before deploying. Not deployed yet.
- **Which input types?** Proposed first version: `.csv` and `.xlsx`; not `.xls` or macro-enabled `.xlsm`.
- **Who can see uploaded data?** Only the uploader's active session should hold the data. No named-account login is required. Anyone with access to a deployed app URL may still open the app and upload their own separate session data.
- **How long should uploaded data be retained?** Only for the active session; a refresh/new session should show the bundled sample, and uploaded data should not be restored.

## Completed Phase: Progress, Dataset-Aware Checks, and Custom Dashboards

**Purpose:** Make upload processing understandable on large files, let users choose checks that fit their actual columns or define their own, and build charts from the uploaded dataset instead of showing the same fixed charts for every file.

Implemented in the local Streamlit app. Uploaded rows, check definitions, and chart settings remain in the active session; they are not saved to SQLite or project files.

### Workstream 1: Show Upload Processing Progress

1. [x] Split upload processing into visible stages: reading, mapping/cleaning, categorising, checking rules, and preparing dashboard results.
2. [x] Add progress reporting from the processing functions to the Streamlit UI. Show a progress bar, current stage, and rows completed out of total where row-level progress is available.
3. [x] Process long row-based stages in batches or counted row loops so progress can update during categorisation and anomaly checks; preserve deterministic results and existing validation.
4. [x] Show a running "Reading file" state when file parsing cannot report incremental progress, then switch to a percentage once the row count is known.
5. [x] Disable repeat processing while a run is active, and show errors as errors rather than displaying a completed state.
6. [x] Keep a simple non-UI processing path for tests and existing callers; progress reporting is optional.

### Workstream 2: Make Review Checks Dataset-Aware and User-Extensible

1. [x] Profile the mapped upload before processing: available columns, inferred types, missing values, and whether fields are usable for each built-in check.
2. [x] Recommend and enable only checks supported by the mapped data. For example, a weekend check needs a usable date; a duplicate check needs its comparison fields; a missing-receipt check needs both amount and receipt information.
3. [x] Explain why a built-in check is available or unavailable, and let the user enable or disable available checks before processing.
4. [x] Add a guided custom-check builder. Let users name a check, select a mapped or additional source field, choose a type-appropriate operator, and enter a value or threshold.
5. [x] Support up to three simple conditions combined with AND; do not accept or execute user-entered Python or arbitrary code. Let users add, edit, enable/disable, and remove custom checks.
6. [x] Validate each definition against the available field type before processing and show a useful message for invalid or unsupported definitions.
7. [x] Apply custom checks to rows, include their names and evidence in each row's explanation, and include them in the review breakdown and exported result.
8. [x] Keep the check configuration and results isolated to the active upload session.

### Workstream 3: Make Uploaded-Data Charts Configurable

1. [x] Use the dataset profile to recommend useful default charts from the columns that actually exist; retain clear empty states when the data cannot support a chart.
2. [x] Add a chart builder with chart type, horizontal axis, numeric value, optional grouping/series, and aggregation (sum, count, or average).
3. [x] Support bar, line, and scatter charts, with clear messages when selected fields do not fit the chart.
4. [x] Let users add, edit, remove, and reorder charts. Include filters for review status and selected anomaly/custom-check reasons.
5. [x] Avoid misleading aggregation across currencies by separating currency totals in chart facets.
6. [x] Keep uploaded-dashboard chart choices in the active session and preserve the existing sample dashboard charts.

### Workstream 4: Test, Explain, and Document

1. [x] Add focused tests for progress updates, check compatibility, custom-rule matches and explanations, custom-rule validation, and chart-configuration validation.
2. [x] Test with alternate column names, missing optional fields, and a 2,060-row workbook through the live dashboard; verify a custom rule and user-built chart.
3. [x] Update both guides with the progress display, dataset-aware checks, custom-check builder, chart builder, and limitations.
4. [x] Confirm uploaded data, rule definitions, progress state, and chart configuration are not written to persistent storage.

### Proposed First-Version Decisions

- Keep all current built-in checks available where their required columns exist; recommend defaults based on available data rather than presenting irrelevant checks as usable.
- Build custom checks from a safe form instead of accepting code or formulas.
- Start custom conditions with AND logic; consider OR/nested groups only after the simple builder is validated.
- Offer a small set of chart types and aggregations first, with recommended charts generated from the dataset profile.
- Make upload processing progress determinate after the file has been read and its row count is known. File parsing itself may show a running stage rather than a precise percentage.
- Retain session-only handling for data and user configuration.

### Acceptance Criteria

- Processing shows the current stage and meaningful progress for long-running row work, without claiming completion early.
- The same input and settings produce the same processed rows whether progress reporting is enabled or not.
- The UI explains which built-in checks are usable for the current dataset and why unavailable checks cannot run.
- A user can define a custom check without writing code; matching rows show the check name and the evidence that matched.
- Users can build charts from fields present in their upload, and invalid chart configurations are prevented or explained.
- Charts and review summaries can be filtered by applicable review/anomaly results without merging different currencies into misleading totals.
- Existing sample dashboard behavior and session-only upload privacy continue to work.
