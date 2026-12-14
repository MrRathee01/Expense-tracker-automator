from datetime import datetime
from typing import Callable

import pandas as pd


APPROVAL_LIMIT = 5000.00
Z_SCORE_THRESHOLD = 3.0
MISSING_RECEIPT_LIMIT = 5000.00

RULE_LABELS = {
    "DUPLICATE": "Possible duplicate",
    "AMOUNT_Z_SCORE": "Unusually high amount",
    "JUST_BELOW_APPROVAL_LIMIT": "Just below approval limit",
    "WEEKEND_CLAIM": "Weekend transaction",
    "MISSING_RECEIPT_HIGH_AMOUNT": "Missing receipt for high amount",
}


def detect_anomalies(
    expenses: pd.DataFrame,
    enabled_rules: set[str] | None = None,
    approval_limit: float = APPROVAL_LIMIT,
    z_score_threshold: float = Z_SCORE_THRESHOLD,
    missing_receipt_limit: float = MISSING_RECEIPT_LIMIT,
    progress_callback: Callable[[int, int], None] | None = None,
) -> pd.DataFrame:
    flags = []
    rules = set(RULE_LABELS) if enabled_rules is None else enabled_rules

    def add_flag(row: pd.Series, rule_code: str, severity: str, explanation: str) -> None:
        flag = {
            "txn_id": str(row["txn_id"]),
            "rule_code": rule_code,
            "severity": severity,
            "explanation": explanation,
        }
        if "row_no" in row:
            flag["row_no"] = int(row["row_no"])
        flags.append(flag)

    category_stats = (
        expenses.groupby("category")["amount"]
        .agg(["mean", "std"])
        if "category" in expenses.columns
        else pd.DataFrame()
    )

    duplicate_seen = {}
    total = len(expenses)
    for completed, (_, row) in enumerate(expenses.iterrows(), start=1):
        duplicate_key = (
            row["txn_date"],
            str(row["vendor"]).lower(),
            float(row["amount"]),
            str(row["employee_id"]),
        )
        has_duplicate_context = (
            bool(str(row["txn_date"]).strip())
            and bool(str(row["vendor"]).strip())
            and str(row["vendor"]).lower() != "unknown vendor"
        )
        if "DUPLICATE" in rules and has_duplicate_context:
            previous_txn_id = duplicate_seen.get(duplicate_key)
            if previous_txn_id is not None:
                add_flag(
                    row,
                    "DUPLICATE",
                    "high",
                    f"Matches transaction {previous_txn_id}: same date, vendor, amount, and employee.",
                )
            else:
                duplicate_seen[duplicate_key] = str(row["txn_id"])

        amount = float(row["amount"])
        category = row.get("category")
        if "AMOUNT_Z_SCORE" in rules and category in category_stats.index:
            mean = float(category_stats.loc[category, "mean"])
            std = float(category_stats.loc[category, "std"]) if pd.notna(category_stats.loc[category, "std"]) else 0.0
            z_score = (amount - mean) / std if std > 0 else 0.0
            if std > 0 and z_score > z_score_threshold:
                add_flag(
                    row,
                    "AMOUNT_Z_SCORE",
                    "high",
                    f"Amount {amount:,.2f} is {z_score:.2f} standard deviations above "
                    f"the {category} average of {mean:,.2f} (limit: {z_score_threshold:.2f}).",
                )

        if (
            "JUST_BELOW_APPROVAL_LIMIT" in rules
            and 0.98 * approval_limit <= amount < approval_limit
        ):
            add_flag(
                row,
                "JUST_BELOW_APPROVAL_LIMIT",
                "medium",
                f"Amount {amount:,.2f} is within 2% below the approval limit "
                f"of {approval_limit:,.2f}.",
            )

        if "WEEKEND_CLAIM" in rules:
            try:
                txn_date = datetime.strptime(str(row["txn_date"]), "%Y-%m-%d")
                if txn_date.weekday() >= 5:
                    add_flag(
                        row,
                        "WEEKEND_CLAIM",
                        "medium",
                        f"Transaction date {txn_date:%Y-%m-%d} falls on a "
                        f"{txn_date.strftime('%A')}.",
                    )
            except ValueError:
                pass

        if (
            "MISSING_RECEIPT_HIGH_AMOUNT" in rules
            and amount > missing_receipt_limit
            and not str(row.get("receipt_no") or "").strip()
        ):
            add_flag(
                row,
                "MISSING_RECEIPT_HIGH_AMOUNT",
                "high",
                f"Receipt number is blank and amount {amount:,.2f} exceeds "
                f"the receipt-check threshold of {missing_receipt_limit:,.2f}.",
            )
        if progress_callback is not None and (
            completed % 100 == 0 or completed == total
        ):
            progress_callback(completed, total)

    return pd.DataFrame(
        flags,
        columns=["txn_id", "rule_code", "severity", "explanation", "row_no"],
    )
