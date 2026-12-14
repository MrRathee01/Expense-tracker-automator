import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from rapidfuzz import process


REQUIRED_COLUMNS = [
    "txn_id",
    "txn_date",
    "employee_id",
    "department",
    "vendor",
    "description",
    "amount",
    "currency",
    "payment_mode",
    "receipt_no",
]

COLUMN_LABELS = {
    "amount": "Amount (required)",
    "txn_date": "Date (optional)",
    "vendor": "Vendor / merchant (optional)",
    "description": "Description (optional)",
    "txn_id": "Transaction ID (optional)",
    "employee_id": "Employee (optional)",
    "department": "Department (optional)",
    "currency": "Currency (optional)",
    "payment_mode": "Payment method (optional)",
    "receipt_no": "Receipt / invoice (optional)",
}

COLUMN_ALIASES = {
    "amount": [
        "amount", "transaction amount", "txn amount", "transaction value", "total amount",
        "total", "spend", "spending", "expense amount", "claim amount", "paid amount",
        "amount spent", "spend amount", "net amount", "debit amount", "debit", "cost",
        "value", "amount inr", "amount usd", "amount gbp", "amount eur",
    ],
    "txn_date": [
        "txn date", "transaction date", "date of transaction", "date", "expense date",
        "invoice date", "purchase date", "bill date", "payment date", "entry date",
    ],
    "vendor": [
        "vendor", "vendor name", "merchant", "merchant name", "payee", "supplier",
        "supplier name", "store", "shop", "counterparty", "recipient",
    ],
    "description": [
        "description", "transaction description", "details", "memo", "narration",
        "purpose", "particulars", "item description", "notes",
    ],
    "txn_id": [
        "txn id", "transaction id", "transaction number", "txn number", "expense id",
        "claim id", "reference id", "record id", "receipt id", "id",
    ],
    "employee_id": [
        "employee", "employee id", "employee name", "staff", "staff id", "user",
        "user id", "requester", "claimant",
    ],
    "department": ["department", "dept", "team", "cost center", "business unit", "division"],
    "currency": ["currency", "currency code", "currency type"],
    "payment_mode": [
        "payment mode", "payment method", "payment type", "method", "card type",
    ],
    "receipt_no": [
        "receipt", "receipt no", "receipt number", "invoice", "invoice no",
        "invoice number", "bill number", "document number",
    ],
}


class ExpenseRow(BaseModel):
    model_config = ConfigDict(extra="ignore")

    txn_id: str
    txn_date: str
    employee_id: str
    department: str
    vendor: str
    description: str
    amount: float = Field(gt=0)
    currency: str
    payment_mode: str
    receipt_no: str = ""


CANONICAL_VENDORS = [
    "Uber",
    "OYO",
    "IndiGo",
    "IRCTC",
    "Zomato",
    "Swiggy",
    "Cafe Coffee Day",
    "Subway",
    "Microsoft",
    "Adobe",
    "AWS",
    "Slack",
    "Staples",
    "Amazon Business",
    "Office Depot",
    "Stationery Hub",
    "BSES",
    "Airtel",
    "Jio",
    "Tata Power",
    "Meta Ads",
    "Google Ads",
    "LinkedIn",
    "PrintCraft",
    "Coursera",
    "Udemy",
    "LinkedIn Learning",
    "Skillsoft",
    "Local Store",
    "Event Partner",
    "Courier Plus",
    "Misc Vendor",
]


def parse_date(value: Any) -> str:
    if pd.isna(value) or str(value).strip() == "":
        raise ValueError("missing txn_date")
    parsed = pd.to_datetime(value, errors="coerce", format="mixed", dayfirst=True)
    if pd.isna(parsed):
        raise ValueError("invalid txn_date")
    return parsed.strftime("%Y-%m-%d")


def parse_amount(value: Any) -> float:
    if pd.isna(value) or str(value).strip() == "":
        raise ValueError("missing amount")
    cleaned = re.sub(r"[^0-9.\-]", "", str(value))
    if cleaned in {"", ".", "-"}:
        raise ValueError("invalid amount")
    amount = float(cleaned)
    if amount <= 0:
        raise ValueError("amount must be positive")
    return round(amount, 2)


def canonical_vendor(value: Any) -> str:
    if pd.isna(value) or str(value).strip() == "":
        return "Unknown Vendor"
    text = str(value).strip()
    text = re.sub(r"\s*\*tr[ip]+.*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+(india|inc|llc)$", "", text, flags=re.IGNORECASE)
    match = process.extractOne(text, CANONICAL_VENDORS)
    if match and match[1] >= 82:
        return str(match[0])
    return text.title()


def validate_columns(frame: pd.DataFrame) -> list[str]:
    mapping = infer_column_mapping(frame)
    if mapping["amount"] is None:
        raise ValueError(
            "Couldn't identify an amount column. Choose the column containing each expense amount."
        )
    return [column for column, source in mapping.items() if source is not None]


def normalize_header(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).strip().lower())


def infer_column_mapping(frame: pd.DataFrame) -> dict[str, str | None]:
    headers = [str(column) for column in frame.columns]
    normalized_aliases = {
        field: {normalize_header(alias) for alias in aliases}
        for field, aliases in COLUMN_ALIASES.items()
    }
    mapping: dict[str, str | None] = {field: None for field in REQUIRED_COLUMNS}
    used_headers: set[str] = set()

    for field in COLUMN_LABELS:
        for header in headers:
            if header in used_headers:
                continue
            if normalize_header(header) in normalized_aliases[field]:
                mapping[field] = header
                used_headers.add(header)
                break

    for field in COLUMN_LABELS:
        if mapping[field] is not None:
            continue
        aliases = [
            normalize_header(alias)
            for alias in COLUMN_ALIASES[field]
            if len(normalize_header(alias)) >= 5
        ]
        best_header = None
        best_score = 0
        for header in headers:
            if header in used_headers:
                continue
            normalized = normalize_header(header)
            score = max((process.extractOne(normalized, [alias])[1] for alias in aliases), default=0)
            if field == "amount" and "amount" in normalized:
                score = max(score, 96)
            if field == "txn_date" and "date" in normalized:
                score = max(score, 96)
            if score > best_score:
                best_header = header
                best_score = score
        if best_score >= 90 and best_header is not None:
            mapping[field] = best_header
            used_headers.add(best_header)

    return mapping


def normalize_expense_columns(
    frame: pd.DataFrame,
    column_mapping: dict[str, str | None] | None = None,
    default_currency: str = "INR",
) -> tuple[pd.DataFrame, dict[str, str | None]]:
    inferred = infer_column_mapping(frame)
    mapping = inferred.copy()
    if column_mapping is not None:
        mapping.update(column_mapping)

    available_headers = {str(column) for column in frame.columns}
    for field, source in mapping.items():
        if source is not None and source not in available_headers:
            raise ValueError(f"The selected {COLUMN_LABELS[field]} column is no longer available.")
    chosen_headers = [source for source in mapping.values() if source is not None]
    if len(chosen_headers) != len(set(chosen_headers)):
        raise ValueError("Each source column can only be assigned to one expense field.")
    if mapping["amount"] is None:
        raise ValueError(
            "Couldn't identify an amount column. Choose the column containing each expense amount."
        )

    defaults = {
        "txn_id": [f"ROW-{index + 1:06d}" for index in range(len(frame))],
        "txn_date": "",
        "employee_id": "Unknown Employee",
        "department": "Unspecified",
        "vendor": "Unknown Vendor",
        "description": "",
        "amount": None,
        "currency": default_currency.strip().upper() or "UNKNOWN",
        "payment_mode": "",
        "receipt_no": "",
    }
    normalized = pd.DataFrame(index=frame.index)
    for field in REQUIRED_COLUMNS:
        source = mapping[field]
        normalized[field] = frame[source] if source is not None else defaults[field]
    return normalized, mapping


def _text_or_default(value: Any, default: str) -> str:
    if pd.isna(value):
        return default
    text = str(value).strip()
    return text if text else default


def clean_frame(
    frame: pd.DataFrame,
    progress_callback: Callable[[int, int], None] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    frame, _ = normalize_expense_columns(frame)

    cleaned_rows = []
    rejected_rows = []
    seen = set()
    total = len(frame)

    for completed, (position, raw) in enumerate(frame.iterrows(), start=1):
        raw_json = json.dumps(raw.to_dict(), default=str)
        try:
            txn_id = _text_or_default(raw["txn_id"], f"ROW-{position + 1:06d}")

            txn_date = "" if _text_or_default(raw["txn_date"], "") == "" else parse_date(raw["txn_date"])
            amount = parse_amount(raw["amount"])
            vendor = canonical_vendor(raw["vendor"])
            duplicate_key = (
                txn_date,
                _text_or_default(raw["employee_id"], "Unknown Employee"),
                vendor.lower(),
                amount,
            )
            has_duplicate_context = bool(txn_date) and vendor != "Unknown Vendor"
            is_duplicate = has_duplicate_context and duplicate_key in seen
            if has_duplicate_context:
                seen.add(duplicate_key)

            values = {
                "txn_id": txn_id,
                "txn_date": txn_date,
                "employee_id": _text_or_default(raw["employee_id"], "Unknown Employee"),
                "department": _text_or_default(raw["department"], "Unspecified"),
                "vendor": vendor,
                "description": _text_or_default(raw["description"], ""),
                "amount": amount,
                "currency": _text_or_default(raw["currency"], "INR").upper(),
                "payment_mode": _text_or_default(raw["payment_mode"], ""),
                "receipt_no": _text_or_default(raw["receipt_no"], ""),
            }
            validated = ExpenseRow.model_validate(values)
            cleaned_rows.append(validated.model_dump() | {"is_duplicate": is_duplicate, "row_no": position + 2})
        except (ValidationError, ValueError, TypeError) as exc:
            rejected_rows.append({
                "row_no": position + 2,
                "raw_json": raw_json,
                "error": str(exc),
            })
        if progress_callback is not None and (
            completed % 100 == 0 or completed == total
        ):
            progress_callback(completed, total)

    return pd.DataFrame(cleaned_rows), pd.DataFrame(rejected_rows)


def clean_workbook(path: str | Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    return clean_frame(pd.read_excel(path))
