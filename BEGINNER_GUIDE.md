# Beginner's Guide to Expense Tracker Automator

Welcome! This guide explains what the project does, how to start it, and how to make sense of the results. You do not need to understand Python before trying the basic steps.

> **Please note:** This is a learning project and all supplied company, employee, and expense data is made up. The normal categoriser uses written rules. The upload page also has an optional AI fallback that is off by default; if enabled, low-confidence vendor names and descriptions are sent to a third-party provider. Do not use it with confidential data or rely on it as a production finance or fraud-detection system.

## 1. What did we build?

The project takes an expense spreadsheet that may have inconsistent dates, vendor names, amounts, or missing information. It then:

1. Checks and cleans the rows it can use.
2. Standardises some vendor names and amounts.
3. Suggests one of eight expense categories.
4. Flags transactions that may deserve a closer look.
5. Saves command-line sample runs and a copy of each original row in a local SQLite database.
6. Lets you upload a CSV or Excel file in the dashboard and temporarily processes it in your active app session.
7. Shows spending and a review queue in a small web dashboard.

Think of it as a helpful first-pass assistant. It does not decide whether a flagged expense is improper. A person should review the evidence and make that decision.

## 2. What is included?

| File or folder | In everyday terms |
| --- | --- |
| `generate_data.py` | Makes a repeatable sample spreadsheet with intentionally messy data |
| `data/messy_expenses.xlsx` | Sample input workbook to practise with |
| `data/ground_truth.csv` | Answer key for testing the sample; do not use it as pipeline input |
| `pipeline.py` | Runs the data through the project and saves results |
| `clean.py` | Recognises common column-name variations, parses dates and amounts, and standardises vendors |
| `categorise.py` | Suggests a category from known vendor and description rules |
| `llm_categorise.py` | Optionally asks an AI provider to review low-confidence categories |
| `anomalies.py` | Checks for possible duplicates, high amounts, weekend claims, and other rules |
| `custom_checks.py` | Applies safe, user-defined checks to uploaded data |
| `chart_config.py` | Validates that a custom chart fits the fields in an upload |
| `expense_tracker.sqlite` | Local database created by the pipeline; stores results and original rows |
| `app.py` | Dashboard and review queue shown in your browser |
| `session_upload.py` | Reads and processes dashboard uploads in memory, without saving them to the shared database |
| `review.py` | Saves your approve, change, or reject decision |
| `measure.py` | Compares sample predictions with the sample answer key |
| `benchmark.py` | Calculates a time comparison from a manual time that you provide |
| `prepare_accuracy_samples.py` | Creates separate blank worksheets for calibration and blind evaluation |
| `evaluate_categorisation.py` | Scores rules-only and optional rules-plus-AI predictions |
| `prepare_benchmark_sample.py` | Creates the fixed 100-row synthetic timing workbook |
| `tests/` | Small automated checks for important parts of the code |
| `sql/` | Example questions you can ask the database |
| `USER_GUIDE.md` | Local-only operator notes; not included in the public repository |
| `ROADMAP.md` | Local-only planning notes; not included in the public repository |

## 3. Start the project

### First time only: install the project packages

Open the project folder in VS Code. Open **Terminal → New Terminal** and check that the terminal is in the `Expense tracker` folder. If it is not, use:

```powershell
cd "$HOME\OneDrive\Desktop\Expense tracker"
```

Create the virtual environment if the `.venv` folder does not already exist:

```powershell
python -m venv .venv
```

Install the project's packages into that environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Optional: configure AI suggestions

The app does not need an API key unless you choose to use AI. To configure one locally, create the secrets file:

```powershell
notepad .streamlit\secrets.toml
```

Add your `LLM_API_KEY` and `LLM_MODEL`; `LLM_BASE_URL` is optional for an OpenAI-compatible provider. Before AI categorisation, the app copies these secret values into its runtime environment. `.streamlit\secrets.toml` is ignored by Git; never commit a real key. For a hosted app, add the same settings to the hosting provider's secrets page. Set a spending limit on the provider key.

The virtual environment is a private set of Python tools for this project. You can use its Python directly as shown, so activating it is optional.

### Each time you want to use the project

From the VS Code terminal, start the dashboard:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the address printed by Streamlit, usually `http://localhost:8501`.

- To use **Sample dashboard**, run the sample pipeline first if you have not already:

```powershell
.\.venv\Scripts\python.exe pipeline.py
```

- To use **Upload a file**, you can upload directly from the dashboard; no pipeline command is needed.

Keep the terminal open while using the dashboard. Press `Ctrl+C` in the terminal when you want to stop it.

### Optional: activate the virtual environment

You can activate `.venv` once per terminal session:

```powershell
.\.venv\Scripts\Activate.ps1
```

After activation, use the shorter commands:

```powershell
python pipeline.py
streamlit run app.py
```

If PowerShell blocks activation, use the direct `.venv\Scripts\python.exe` commands above instead.

## 4. Practise with the sample data

The sample workbook is already generated. To make a fresh copy of the same seeded sample, run:

```powershell
.\.venv\Scripts\python.exe generate_data.py
```

This replaces the sample input and its ground-truth answer key in `data`. If you have put your own files there, copy them elsewhere first.

Run the pipeline:

```powershell
.\.venv\Scripts\python.exe pipeline.py
```

The pipeline prints a small summary:

- `row_count`: rows that passed the basic cleaning and validation.
- `rejected_count`: rows it could not safely clean, for example because a required date or amount was missing or invalid.
- `run_seconds`: approximate time for this local run.

The raw workbook is not edited by the pipeline. Original row values are saved in the database so results can be traced back.

## 5. Understand the dashboard

The dashboard has two tabs:

### Dashboard tab

- **Total spend:** sum of the included transaction amounts.
- **Transactions:** number of transactions in the selected month and department.
- **Needs review:** transactions that have at least one anomaly flag or a low-confidence category suggestion.
- **Open flags:** transactions with one or more anomaly flags. It counts flagged transactions, not the total number of individual rules.
- **Why transactions need review:** for uploads, breaks down queued rows into confidence-only, anomaly-only, and both. It also shows how many rows matched each selected check. A row is counted once in the queue, even if several reasons apply.
- **Spend by category:** total amount assigned to each category.
- **Monthly trend:** total spend in each month.
- **Top vendors:** vendors with the largest total spend.
- **Flag list:** flagged transactions and the rule names that fired.
- **Export final report:** downloads the currently filtered dashboard rows as a CSV file.

Use the Month and Department filters to narrow the dashboard. Use **Refresh data** after running the pipeline again.

### Upload your own file

1. Select **Upload a file**.
2. Choose a `.csv` or `.xlsx` file from your computer.
3. Check the preview and the suggested column matches. Adjust them if needed.
4. Open **Dataset profile and check availability** to see detected fields and which built-in checks those fields support. Checks that need missing columns are disabled.
5. In **Add a custom check**, choose a name, field, condition, and value. You can combine up to three conditions that must all match. You can edit, switch off, or remove your custom checks. The builder does not run code you type.
6. In **Choose review and anomaly checks**, uncheck any available built-in check you do not want to run, set the confidence threshold, and adjust numeric thresholds if needed.
7. Leave the AI consent box unchecked for rules-only processing. If you opt in, read the disclosure first: only low-confidence vendor names and descriptions are sent to the configured provider, but those details leave this app. The upload screen limits requests to at most 200 unique pairs. The provider may charge for requests.
8. Select **Process dataset**. A status panel shows the current step and progress through row-based work. File reading shows a running status rather than a made-up percentage.
9. Review the run summary and review queue. AI confidence is a model-reported score, not a calibrated probability; low-confidence rows and flagged rows still need human review.
10. Use **Build or change charts** to add charts from your file's fields, select axes and grouping, and choose sum, average, or count. Charts can be edited, reordered, removed, and filtered by review status or anomaly/custom check.
11. Download the filtered results with **Export final report** if needed.

The upload dashboard suggests charts when it finds suitable fields. Spend in different currencies is kept separate in charts. The dashboard also shows how many queued rows were triggered by low confidence only, anomaly checks only, or both. Its per-check counts can overlap: one expense can match multiple checks. In **Review queue**, select an expense to see the suggested category reason and plain-language reasons for every check that matched. These are review hints, not proof of wrongdoing.

The app recognises common alternatives such as `Transaction Date` for the date, `Merchant` for the vendor, and `Total Amount` for the amount. Open **Check or adjust column matching** if a header was not recognised. Only an amount column is essential for spend totals; other fields can be missing and are filled with defaults. If there is no currency column, the app assumes INR by default; change the currency field in the upload mapping if the amounts use another currency. If the file has no amount field, choose the correct amount column manually or the app cannot calculate spending.

When a file contains more than one currency, the dashboard shows amounts separately and does not convert them. Do not compare a combined total across currencies as if it were one currency.

### What happens to an uploaded file?

- Upload processing and review decisions are held in the active Streamlit browser session. They are not written to the sample SQLite database or saved as project files.
- If you explicitly enable AI, only the low-confidence vendor names and descriptions selected for categorisation are sent to the configured third-party provider. The provider may retain or process that data under its own terms.
- A new session, such as after refreshing the page, returns to the sample view. Upload data and its review decisions are not restored.
- Each visitor has a separate session, so one visitor's dashboard does not display another visitor's upload.
- This is session separation, not account sign-in. If the app is deployed, anyone who can open its URL may use it and upload their own separate data. The app has not yet been deployed or reviewed for confidential financial data.

### Review queue tab

Choose an item from the list to see its date, vendor, suggested category, confidence, reason, flag codes, and the specific reason(s) it entered review. For uploads, the explanation includes the selected threshold or matching transaction when relevant.

- **Approve:** accept the suggested category.
- **Save change:** choose a different category and save it.
- **Reject:** mark the transaction as rejected.
- **Reviewer name and Comment:** add who reviewed it and any useful explanation. A reviewer name is not an account or password; the demo has no login system.

For sample data, review decisions are recorded in the database. For an uploaded file, decisions are kept only in the active session and disappear when it ends. A flag is only a reason to check a transaction; it is not a finding of wrongdoing.

## 6. Understand the categories, confidence, and flags

The project uses these categories: Travel, Meals, Software, Office Supplies, Utilities, Marketing, Training, and Other.

The default categoriser is rule-based:

- A recognised vendor can produce a high-confidence category suggestion.
- Otherwise, words in the description may be matched to a category.
- If neither provides a clear match, the suggestion is `Other` with lower confidence.

When AI is off, confidence comes from the vendor or description rule. When AI is on, low-confidence rows may receive a model-suggested category and model-reported confidence. Neither score is a proven probability that the category is right. For uploads, rows below the selected threshold or rows with at least one enabled anomaly flag are sent for review.

Examples of flag names and their default checks:

- `DUPLICATE`: a transaction resembles another row with the same date, vendor, amount, and employee.
- `AMOUNT_Z_SCORE`: the amount is unusually high compared with amounts in its suggested category.
- `JUST_BELOW_APPROVAL_LIMIT`: the amount is within 2% below the configured approval limit (default ₹5,000).
- `WEEKEND_CLAIM`: the transaction date falls on a weekend.
- `MISSING_RECEIPT_HIGH_AMOUNT`: the receipt number is missing and the amount is above the demo limit.

The upload controls let you switch each check on or off. You can also adjust the approval limit, the standard-deviation limit for high amounts, and the missing-receipt threshold. Checks need relevant source data: for example, the missing-receipt check is skipped if no receipt column was mapped. These are simple screening rules; they can produce false alarms and can miss issues.

The numeric thresholds are compared with amounts exactly as they appear in the file. The app does not convert currencies, so take extra care if the dataset contains more than one currency.

## 7. Use your own workbook carefully

For one-off analysis, use the dashboard's **Upload a file** option rather than copying your file into the project's `data` folder. Keep a safe backup of the original. The upload screen tries to match familiar expense column names and lets you correct the matches. At least one column must contain transaction amounts; other fields such as date, vendor, department, employee, currency, and receipt are optional.

Rows with missing or unreadable amounts are rejected; missing optional details are filled with defaults. Upload errors are shown in the dashboard. For command-line sample pipeline failures, check `logs\pipeline.log`.

For now, treat your own workbook as a test only. The project is designed around the sample data and has not been validated for sensitive company data, multi-currency accounting, access control, or production finance workflows. Do not share real or confidential expense records through this demo.

## 8. Understand the reports and test results

After running the pipeline on the generated sample, create category reports with:

```powershell
.\.venv\Scripts\python.exe measure.py
```

This writes files under `reports`:

- `metrics.json`: summary measures such as accuracy, macro F1, auto-approval rate, and anomaly precision/recall.
- `classification_report.csv`: per-category evaluation details.
- `confusion_matrix.csv`: shows which categories were mistaken for other categories.

These measurements are meaningful only when the generated sample is compared with its matching `ground_truth.csv`. Do not use the generated answer key to evaluate real expenses.

### Blind rules-versus-AI evaluation

Create separate 40-row calibration and 160-row evaluation templates:

```powershell
.\.venv\Scripts\python.exe prepare_accuracy_samples.py
```

Fill `manual_category` in both files by looking only at the vendor and description, without viewing predictions. Use one of: Travel, Meals, Software, Office Supplies, Utilities, Marketing, Training, or Other. Keep the calibration and evaluation files separate. To score the rules baseline without an API call:

```powershell
.\.venv\Scripts\python.exe evaluate_categorisation.py
```

For an AI comparison, first configure local Streamlit secrets, review the data-sharing warning, then run:

```powershell
.\.venv\Scripts\python.exe evaluate_categorisation.py --with-llm --threshold 0.80
```

This sends vendor names and descriptions with rule confidence below 0.95 from both samples to the provider to build a calibration curve; it does not send the manual labels. It makes live requests and may incur charges. Check `reports\threshold_calibration.csv` to choose a review threshold from the separate calibration sample, then use that threshold when reporting the held-out comparison. Results are synthetic and are not real-world accuracy guarantees.

### Fair 100-row timing comparison

Create one fixed 100-row sample and use that exact workbook for both the manual and automated workflows:

```powershell
.\.venv\Scripts\python.exe prepare_benchmark_sample.py
```

Time the manual cleaning, categorisation, and checking of `data\benchmark_100.xlsx`. Then run the automated pipeline on the same workbook and note the `batch_id` printed in its result:

```powershell
.\.venv\Scripts\python.exe pipeline.py --input data\benchmark_100.xlsx
```

Measure the human review time for that run, then enter all the measured values:

```powershell
.\.venv\Scripts\python.exe benchmark.py --batch-id <id> --manual-rows 100 --manual-seconds <manual-seconds> --review-seconds <review-seconds>
```

The script refuses mismatched row counts, adds the automated review time to pipeline time, and writes `reports\timing.json`. It does not time the manual work for you. Only report a time-saving figure if the same 100 rows and comparable tasks were actually timed.

## 9. Common problems

| What you see | What to try |
| --- | --- |
| `No such file` or workbook not found | Check that the terminal is in the project folder and `data\messy_expenses.xlsx` exists |
| Amount column not detected | Open **Check or adjust column matching** and select the field containing the expense amounts |
| Sample dashboard says no data | Run the pipeline successfully first |
| Upload is rejected | Check that the file is `.csv` or `.xlsx`, and that its amount values are readable numbers |
| Dashboard does not show the latest run | Click **Refresh data** or restart Streamlit |
| Port 8501 is already in use | Stop the other Streamlit terminal with `Ctrl+C`, or use the alternate port option printed by Streamlit |
| Activation is blocked | Use `.\.venv\Scripts\python.exe` directly rather than activating |
| Need more detail about a failed run | Open `logs\pipeline.log` |

## 10. Run the tests

To check the code's focused tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The tests check examples such as parsing an amount, standardising a vendor, and detecting a duplicate. Passing tests help catch certain mistakes, but do not prove that the project is suitable for real financial decisions.
