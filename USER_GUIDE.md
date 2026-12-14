# Expense Tracker Automator - Operator Guide

## Purpose

Clean, categorise and check expense data. A flag means a row needs checking; it does not prove wrongdoing. All supplied company and transaction data is synthetic.

## Start dashboard and upload a file

From the project folder, start Streamlit:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

In the browser:

1. Choose **Upload a file**.
2. Select a `.csv` or `.xlsx` file.
3. Check the preview and suggested column matches; adjust them if needed.
4. Open **Dataset profile and check availability** to see detected fields, types, and which built-in checks can use your columns.
5. In **Add a custom check**, create your own check using a field and a type-appropriate condition. You can combine up to three conditions; all must match. Existing custom checks can be edited, disabled, or removed.
6. In **Choose review and anomaly checks**, adjust the confidence threshold or turn off any available built-in check. You can also change its numeric thresholds.
7. Select **Process dataset**. The app shows the current processing stage and row progress; file reading shows a running status because the file reader cannot report a reliable percentage.
8. Use the dashboard and review queue; export a CSV report if needed.

The upload dashboard suggests charts based on the fields and review results in your file. Use **Build or change charts** to add, edit, reorder, or remove charts; choose the chart type, axes, grouping, and aggregation. The chart filters can focus on review status or a particular anomaly/custom check. When charting spend in multiple currencies, amounts are separated by currency rather than combined.

The dashboard also explains how many queued rows were triggered by low category confidence only, anomaly checks only, or both. Its rule table counts rows matching each check; a row can match more than one check, so per-rule counts may add up to more than the queue size. Select a row in **Review queue** to see its confidence reason and the evidence for each built-in or custom check. These checks are screening hints, not proof of a problem.

Thresholds compare against the numeric amounts as provided. The app does not convert currencies, so use care with mixed-currency datasets.

Rows that cannot be processed are rejected. The dashboard summarises the processing errors and lets you inspect the affected rows.

Common headers are detected automatically (for example `Transaction Date`, `Merchant`, or `Total Amount`). **Check or adjust column matching** if a field was not recognised. Only the amount column is essential for spend totals; other columns can be absent. If the amount field cannot be detected, select it manually in the mapping controls. If currency is absent, INR is assumed by default and can be changed in the mapping panel; mixed currencies are shown separately without conversion.

Uploaded rows and review decisions stay in the active app session only. They are not saved to the shared database or project files. A page refresh/new session returns to the sample dashboard. There is no account login; anyone who can open a deployed app can use their own separate session.

## Run a sample month

1. Copy the month's workbook to `data\messy_expenses.xlsx`.
2. Close the workbook.
3. Run the pipeline:

```powershell
.\.venv\Scripts\python.exe pipeline.py
```

4. Start the dashboard using the command above.
5. Choose **Sample dashboard**, then review, approve, change or reject uncertain rows.
6. Export the final report.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| Pipeline failed | Read `logs\pipeline.log` |
| Amount column not detected | Select the field containing expense amounts in **Check or adjust column matching** |
| Sample dashboard has no data | Run the pipeline successfully first |
| Upload category is uncertain | Rows below the selected confidence threshold go to the review queue; check the row's explanation |
| Upload is not displayed after refresh | This is expected; uploads are session-only and are not restored |

## VBA note

`RunExpenseCheck.bas` contains VBA code for an Excel button, but `Tracker.xlsm` is not included. The Python commands above work without the workbook.
