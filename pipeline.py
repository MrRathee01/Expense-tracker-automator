import argparse
import json
import logging
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

from anomalies import detect_anomalies
from categorise import CATEGORIES, classify
from clean import clean_workbook


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"
DB_PATH = ROOT / "expense_tracker.sqlite"


def configure_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=LOG_DIR / "pipeline.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )


def initialize_database(engine) -> None:
    statements = [
        """
        CREATE TABLE IF NOT EXISTS batch (
            batch_id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_name TEXT NOT NULL,
            imported_at TEXT NOT NULL,
            row_count INTEGER NOT NULL,
            run_seconds REAL NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS raw_expense (
            raw_id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id INTEGER NOT NULL,
            row_no INTEGER NOT NULL,
            raw_json TEXT NOT NULL,
            FOREIGN KEY(batch_id) REFERENCES batch(batch_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS employee (
            employee_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            department TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS category (
            category_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            monthly_budget REAL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS vendor (
            vendor_id INTEGER PRIMARY KEY AUTOINCREMENT,
            canonical_name TEXT UNIQUE NOT NULL,
            default_category_id INTEGER,
            FOREIGN KEY(default_category_id) REFERENCES category(category_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS expense (
            expense_id INTEGER PRIMARY KEY AUTOINCREMENT,
            raw_id INTEGER NOT NULL,
            txn_id TEXT NOT NULL,
            txn_date TEXT NOT NULL,
            employee_id TEXT NOT NULL,
            vendor_id INTEGER NOT NULL,
            description TEXT,
            amount REAL NOT NULL,
            currency TEXT NOT NULL,
            payment_mode TEXT,
            receipt_no TEXT,
            status TEXT NOT NULL,
            is_duplicate INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(raw_id) REFERENCES raw_expense(raw_id),
            FOREIGN KEY(employee_id) REFERENCES employee(employee_id),
            FOREIGN KEY(vendor_id) REFERENCES vendor(vendor_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS prediction (
            prediction_id INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_id INTEGER NOT NULL,
            category_id INTEGER NOT NULL,
            confidence REAL NOT NULL,
            reason TEXT NOT NULL,
            model TEXT NOT NULL,
            prompt_version TEXT NOT NULL,
            FOREIGN KEY(expense_id) REFERENCES expense(expense_id),
            FOREIGN KEY(category_id) REFERENCES category(category_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS anomaly (
            anomaly_id INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_id INTEGER NOT NULL,
            rule_code TEXT NOT NULL,
            severity TEXT NOT NULL,
            resolved INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(expense_id) REFERENCES expense(expense_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS review (
            review_id INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_id INTEGER NOT NULL,
            final_category_id INTEGER,
            reviewer TEXT NOT NULL,
            reviewed_at TEXT NOT NULL,
            comment TEXT,
            decision TEXT NOT NULL,
            FOREIGN KEY(expense_id) REFERENCES expense(expense_id),
            FOREIGN KEY(final_category_id) REFERENCES category(category_id)
        )
        """,
    ]
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
        for category in CATEGORIES:
            connection.execute(
                text("INSERT OR IGNORE INTO category (name) VALUES (:name)"),
                {"name": category},
            )


def run(input_path: str | Path = DATA_DIR / "messy_expenses.xlsx") -> dict:
    configure_logging()
    start = time.perf_counter()
    input_path = Path(input_path)
    cleaned, rejected = clean_workbook(input_path)

    engine = create_engine(f"sqlite:///{DB_PATH}")
    initialize_database(engine)

    elapsed = time.perf_counter() - start
    imported_at = datetime.now().isoformat(timespec="seconds")

    with engine.begin() as connection:
        batch_result = connection.execute(
            text(
                "INSERT INTO batch (file_name, imported_at, row_count, run_seconds) "
                "VALUES (:file_name, :imported_at, :row_count, :run_seconds)"
            ),
            {
                "file_name": input_path.name,
                "imported_at": imported_at,
                "row_count": len(cleaned),
                "run_seconds": round(elapsed, 3),
            },
        )
        batch_id = batch_result.lastrowid

        source = pd.read_excel(input_path)
        raw_lookup = {
            position + 2: json.dumps(row.to_dict(), default=str)
            for position, row in source.iterrows()
        }

        for _, row in cleaned.iterrows():
            row_no = int(row["row_no"])
            raw_id = connection.execute(
                text(
                    "INSERT INTO raw_expense (batch_id, row_no, raw_json) "
                    "VALUES (:batch_id, :row_no, :raw_json)"
                ),
                {"batch_id": batch_id, "row_no": row_no, "raw_json": raw_lookup.get(row_no, "{}")},
            ).lastrowid

            connection.execute(
                text(
                    "INSERT OR IGNORE INTO employee (employee_id, name, department) "
                    "VALUES (:employee_id, :name, :department)"
                ),
                {
                    "employee_id": row["employee_id"],
                    "name": f"Employee {row['employee_id']}",
                    "department": row["department"],
                },
            )

            connection.execute(
                text(
                    "INSERT OR IGNORE INTO vendor (canonical_name) "
                    "VALUES (:vendor)"
                ),
                {"vendor": row["vendor"]},
            )
            vendor_id = connection.execute(
                text("SELECT vendor_id FROM vendor WHERE canonical_name = :vendor"),
                {"vendor": row["vendor"]},
            ).scalar_one()

            classification = classify(row.to_dict())
            category_id = connection.execute(
                text("SELECT category_id FROM category WHERE name = :name"),
                {"name": classification["category"]},
            ).scalar_one()

            expense_id = connection.execute(
                text(
                    "INSERT INTO expense "
                    "(raw_id, txn_id, txn_date, employee_id, vendor_id, description, amount, "
                    "currency, payment_mode, receipt_no, status, is_duplicate) "
                    "VALUES (:raw_id, :txn_id, :txn_date, :employee_id, :vendor_id, :description, "
                    ":amount, :currency, :payment_mode, :receipt_no, :status, :is_duplicate)"
                ),
                {
                    "raw_id": raw_id,
                    "txn_id": row["txn_id"],
                    "txn_date": row["txn_date"],
                    "employee_id": row["employee_id"],
                    "vendor_id": vendor_id,
                    "description": row["description"],
                    "amount": row["amount"],
                    "currency": row["currency"],
                    "payment_mode": row["payment_mode"],
                    "receipt_no": row["receipt_no"],
                    "status": "cleaned",
                    "is_duplicate": int(bool(row["is_duplicate"])),
                },
            ).lastrowid

            connection.execute(
                text(
                    "INSERT INTO prediction "
                    "(expense_id, category_id, confidence, reason, model, prompt_version) "
                    "VALUES (:expense_id, :category_id, :confidence, :reason, :model, 'rule-v1')"
                ),
                {
                    "expense_id": expense_id,
                    "category_id": category_id,
                    "confidence": classification["confidence"],
                    "reason": classification["reason"],
                    "model": classification["model"],
                },
            )

        expense_frame = pd.read_sql(
            text(
                "SELECT e.expense_id, e.txn_id, e.txn_date, e.employee_id, "
                "e.description, e.amount, e.currency, e.receipt_no, e.is_duplicate, "
                "v.canonical_name AS vendor, c.name AS category "
                "FROM expense e "
                "JOIN raw_expense re ON re.raw_id = e.raw_id "
                "JOIN vendor v ON v.vendor_id = e.vendor_id "
                "JOIN prediction p ON p.expense_id = e.expense_id "
                "JOIN category c ON c.category_id = p.category_id "
                "WHERE re.batch_id = :batch_id"
            ),
            connection,
            params={"batch_id": batch_id},
        )

    if not expense_frame.empty:
        anomaly_frame = detect_anomalies(expense_frame)
        anomaly_by_expense = {}
        txn_to_expense = dict(zip(expense_frame["txn_id"], expense_frame["expense_id"]))
        for _, flag in anomaly_frame.iterrows():
            anomaly_by_expense.setdefault(txn_to_expense[str(flag["txn_id"])], []).append(flag.to_dict())

        with engine.begin() as connection:
            for _, expense in expense_frame.iterrows():
                expense_id = int(expense["expense_id"])
                flags = anomaly_by_expense.get(expense_id, [])
                for flag in flags:
                    connection.execute(
                        text(
                            "INSERT INTO anomaly (expense_id, rule_code, severity, resolved) "
                            "VALUES (:expense_id, :rule_code, :severity, 0)"
                        ),
                        {
                            "expense_id": expense_id,
                            "rule_code": flag["rule_code"],
                            "severity": flag["severity"],
                        },
                    )

                prediction = connection.execute(
                    text(
                        "SELECT confidence FROM prediction "
                        "WHERE expense_id = :expense_id"
                    ),
                    {"expense_id": expense_id},
                ).scalar_one()
                status = "needs_review" if flags or float(prediction) < 0.80 else "auto_approved"
                connection.execute(
                    text("UPDATE expense SET status = :status WHERE expense_id = :expense_id"),
                    {"status": status, "expense_id": expense_id},
                )

    report = {
        "batch_id": batch_id,
        "row_count": len(cleaned),
        "rejected_count": len(rejected),
        "run_seconds": round(time.perf_counter() - start, 3),
    }
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE batch SET run_seconds = :run_seconds WHERE batch_id = :batch_id"),
            {"run_seconds": report["run_seconds"], "batch_id": batch_id},
        )
    logging.info("Pipeline completed: %s", report)
    print(json.dumps(report, indent=2))
    engine.dispose()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clean, categorise, and check an expense workbook.")
    parser.add_argument(
        "--input",
        type=Path,
        default=DATA_DIR / "messy_expenses.xlsx",
        help="Excel workbook to process (defaults to the bundled sample workbook).",
    )
    arguments = parser.parse_args()
    run(arguments.input)
