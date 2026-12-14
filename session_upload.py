import csv
from io import BytesIO
from pathlib import Path
from typing import Callable
from zipfile import BadZipFile

import pandas as pd
from openpyxl.utils.exceptions import InvalidFileException

from anomalies import (
    APPROVAL_LIMIT,
    MISSING_RECEIPT_LIMIT,
    RULE_LABELS,
    Z_SCORE_THRESHOLD,
    detect_anomalies,
)
from categorise import classify
from clean import COLUMN_LABELS, REQUIRED_COLUMNS, clean_frame, normalize_expense_columns
from custom_checks import apply_custom_checks, infer_field_type, validate_custom_rules
from llm_categorise import categorise_with_llm, settings_from_mapping


SUPPORTED_EXTENSIONS = {".csv", ".xlsx"}
REVIEW_THRESHOLD = 0.80
BUILTIN_REQUIREMENTS = {
    "DUPLICATE": ("txn_date", "vendor", "employee_id", "amount"),
    "AMOUNT_Z_SCORE": ("amount",),
    "JUST_BELOW_APPROVAL_LIMIT": ("amount",),
    "WEEKEND_CLAIM": ("txn_date",),
    "MISSING_RECEIPT_HIGH_AMOUNT": ("amount", "receipt_no"),
}
DEFAULT_UPLOAD_CHECKS = {
    "confidence_threshold": REVIEW_THRESHOLD,
    "enabled_rules": list(RULE_LABELS),
    "approval_limit": APPROVAL_LIMIT,
    "z_score_threshold": Z_SCORE_THRESHOLD,
    "missing_receipt_limit": MISSING_RECEIPT_LIMIT,
    "custom_rules": [],
}


def source_field_key(column: str) -> str:
    return f"source::{column}"


def profile_upload(
    source: pd.DataFrame,
    column_mapping: dict[str, str | None],
) -> dict:
    fields = {}
    mapped_columns = {column for column in column_mapping.values() if column is not None}
    fixed_types = {
        "txn_date": "date",
        "amount": "numeric",
        "currency": "text",
        "employee_id": "text",
        "department": "text",
        "vendor": "text",
        "description": "text",
        "txn_id": "text",
        "payment_mode": "text",
        "receipt_no": "text",
    }

    for field in REQUIRED_COLUMNS:
        source_column = column_mapping.get(field)
        if source_column is None:
            continue
        values = source[source_column]
        present = values.notna()
        if pd.api.types.is_object_dtype(values.dtype) or pd.api.types.is_string_dtype(values.dtype):
            present &= values.astype("string").str.strip().ne("").fillna(False)
        fields[field] = {
            "label": COLUMN_LABELS.get(field, field),
            "type": fixed_types.get(field) or infer_field_type(values),
            "missing": int((~present).sum()),
            "distinct": int(values[present].nunique(dropna=True)),
        }

    for column in source.columns:
        label = str(column)
        if column in mapped_columns:
            continue
        key = source_field_key(label)
        values = source[column]
        present = values.notna()
        if pd.api.types.is_object_dtype(values.dtype) or pd.api.types.is_string_dtype(values.dtype):
            present &= values.astype("string").str.strip().ne("").fillna(False)
        fields[key] = {
            "label": label,
            "type": infer_field_type(values),
            "missing": int((~present).sum()),
            "distinct": int(values[present].nunique(dropna=True)),
        }

    fields["category"] = {
        "label": "Suggested category",
        "type": "text",
        "missing": 0,
        "distinct": 0,
    }
    fields["confidence"] = {
        "label": "Category confidence",
        "type": "numeric",
        "missing": 0,
        "distinct": 0,
    }

    available_checks = {}
    for rule, required_fields in BUILTIN_REQUIREMENTS.items():
        missing_fields = [
            field
            for field in required_fields
            if (
                column_mapping.get(field) is None
                or fields.get(field, {}).get("distinct", 0) == 0
            )
        ]
        available_checks[rule] = {
            "available": not missing_fields,
            "reason": (
                "Available from the mapped columns."
                if not missing_fields
                else "Needs usable mapped " + ", ".join(
                    COLUMN_LABELS.get(field, field).replace(" (optional)", "").replace(" (required)", "").lower()
                    for field in missing_fields
                ) + "."
            ),
        }

    return {
        "fields": fields,
        "field_types": {field: details["type"] for field, details in fields.items()},
        "field_labels": {field: details["label"] for field, details in fields.items()},
        "checks": available_checks,
    }


def read_uploaded_frame(file_name: str, content: bytes) -> pd.DataFrame:
    extension = Path(file_name).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("Upload a .csv or .xlsx file.")
    if not content:
        raise ValueError("The uploaded file is empty.")

    try:
        if extension == ".csv":
            sample = content[:8192].decode("utf-8-sig")
            try:
                delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
            except csv.Error:
                delimiter = ","
            frame = pd.read_csv(BytesIO(content), sep=delimiter, encoding="utf-8-sig")
        else:
            frame = pd.read_excel(BytesIO(content))
    except (
        BadZipFile,
        InvalidFileException,
        UnicodeDecodeError,
        pd.errors.ParserError,
        ValueError,
        OSError,
    ) as exc:
        raise ValueError("The file could not be read. Check that it is a valid CSV or Excel file.") from exc

    if frame.empty:
        raise ValueError("The file contains no expense rows.")
    return frame


def process_upload(
    file_name: str,
    content: bytes,
    column_mapping: dict[str, str | None] | None = None,
    default_currency: str = "INR",
    checks: dict | None = None,
    progress_callback: Callable[[float, str], None] | None = None,
    llm_settings: dict | None = None,
) -> dict:
    supplied_checks = checks or {}
    selected_checks = {**DEFAULT_UPLOAD_CHECKS, **supplied_checks}
    try:
        confidence_threshold = float(selected_checks["confidence_threshold"])
        approval_limit = float(selected_checks["approval_limit"])
        z_score_threshold = float(selected_checks["z_score_threshold"])
        missing_receipt_limit = float(selected_checks["missing_receipt_limit"])
        requested_rules = set(selected_checks["enabled_rules"])
    except (TypeError, ValueError) as exc:
        raise ValueError("Review checks and thresholds must contain valid values.") from exc

    if not 0 <= confidence_threshold <= 1:
        raise ValueError("The confidence threshold must be between 0 and 1.")
    if approval_limit <= 0 or missing_receipt_limit < 0 or z_score_threshold <= 0:
        raise ValueError("Anomaly thresholds must be positive (receipt threshold may be zero).")
    unknown_rules = requested_rules.difference(RULE_LABELS)
    if unknown_rules:
        raise ValueError(f"Unknown anomaly check(s): {', '.join(sorted(unknown_rules))}.")

    if progress_callback is not None:
        progress_callback(0.01, "Reading file...")
    source = read_uploaded_frame(file_name, content)
    if progress_callback is not None:
        progress_callback(0.10, f"Read {len(source):,} rows. Checking column mappings...")
    normalized, detected_mapping = normalize_expense_columns(
        source,
        column_mapping,
        default_currency,
    )
    profile = profile_upload(source, detected_mapping)
    if "enabled_rules" not in supplied_checks:
        requested_rules = {
            rule
            for rule, details in profile["checks"].items()
            if details["available"]
        }
    unavailable_rules = {
        rule for rule in requested_rules
        if not profile["checks"][rule]["available"]
    }
    if unavailable_rules:
        unavailable = ", ".join(sorted(unavailable_rules))
        raise ValueError(f"Selected check(s) cannot run with these mapped columns: {unavailable}.")

    custom_rules = validate_custom_rules(
        selected_checks["custom_rules"],
        profile["field_types"],
    )
    selected_checks = {
        "confidence_threshold": confidence_threshold,
        "enabled_rules": [rule for rule in RULE_LABELS if rule in requested_rules],
        "approval_limit": approval_limit,
        "z_score_threshold": z_score_threshold,
        "missing_receipt_limit": missing_receipt_limit,
        "custom_rules": custom_rules,
        "use_ai": bool(supplied_checks.get("use_ai", False)),
    }

    if progress_callback is not None:
        progress_callback(0.14, "Cleaning and validating rows...")

    def update_clean_progress(completed: int, total: int) -> None:
        if progress_callback is not None:
            fraction = 0.14 + 0.22 * completed / max(total, 1)
            progress_callback(
                fraction,
                f"Cleaning and validating rows: {completed:,} of {total:,}",
            )

    cleaned, rejected = clean_frame(normalized, progress_callback=update_clean_progress)

    if cleaned.empty:
        raise ValueError("No rows could be processed. Check the date and amount fields.")

    prediction_chunks = []
    total_cleaned = len(cleaned)
    for start in range(0, total_cleaned, 500):
        chunk = cleaned.iloc[start : start + 500]
        predictions = chunk.apply(
            lambda row: classify(row.to_dict()),
            axis=1,
            result_type="expand",
        )
        prediction_chunks.append(predictions.reset_index(drop=True))
        completed = min(start + len(chunk), total_cleaned)
        if progress_callback is not None:
            fraction = 0.36 + 0.30 * completed / total_cleaned
            progress_callback(
                fraction,
                f"Categorising rows: {completed:,} of {total_cleaned:,}",
            )
    expenses = pd.concat(
        [cleaned.reset_index(drop=True), pd.concat(prediction_chunks, ignore_index=True)],
        axis=1,
    )
    llm_stats = None
    if selected_checks["use_ai"]:
        settings = settings_from_mapping(llm_settings or {})
        if progress_callback is not None:
            progress_callback(0.66, "Applying optional AI suggestions to uncertain categories...")
        expenses, llm_stats = categorise_with_llm(
            expenses,
            threshold=confidence_threshold,
            api_key=settings["api_key"],
            model=settings["model"],
            base_url=settings["base_url"],
        )

    unused_columns = [
        column for column in source.columns
        if column not in {value for value in detected_mapping.values() if value is not None}
    ]
    if unused_columns:
        source_positions = cleaned["row_no"].astype(int).to_numpy() - 2
        raw_fields = source.iloc[source_positions].reset_index(drop=True)
        for column in unused_columns:
            expenses[source_field_key(str(column))] = raw_fields[column].to_numpy()

    expenses["expense_id"] = expenses["row_no"]
    expenses["flags"] = ""
    expenses["flag_resolved"] = False
    expenses["reviewer"] = ""
    expenses["reviewed_at"] = ""
    expenses["comment"] = ""
    expenses["decision"] = ""

    if progress_callback is not None:
        progress_callback(0.67, "Checking selected anomaly rules...")

    def update_anomaly_progress(completed: int, total: int) -> None:
        if progress_callback is not None:
            fraction = 0.67 + 0.20 * completed / max(total, 1)
            progress_callback(
                fraction,
                f"Checking anomaly rules: {completed:,} of {total:,}",
            )

    anomaly_rows = detect_anomalies(
        expenses,
        enabled_rules=set(selected_checks["enabled_rules"]),
        approval_limit=approval_limit,
        z_score_threshold=z_score_threshold,
        missing_receipt_limit=missing_receipt_limit,
        progress_callback=update_anomaly_progress,
    )
    if detected_mapping["receipt_no"] is None and not anomaly_rows.empty:
        anomaly_rows = anomaly_rows[anomaly_rows["rule_code"] != "MISSING_RECEIPT_HIGH_AMOUNT"]

    if custom_rules:
        if progress_callback is not None:
            progress_callback(0.88, "Applying custom checks...")

        def update_custom_progress(completed: int, total: int) -> None:
            if progress_callback is not None:
                fraction = 0.88 + 0.08 * completed / max(total, 1)
                progress_callback(
                    fraction,
                    f"Applying custom checks: {completed:,} of {total:,}",
                )

        custom_anomalies = apply_custom_checks(
            expenses,
            custom_rules,
            profile["field_labels"],
            progress_callback=update_custom_progress,
        )
        anomaly_rows = pd.concat([anomaly_rows, custom_anomalies], ignore_index=True)

    if progress_callback is not None:
        progress_callback(0.97, "Preparing review explanations and dashboard...")
    if not anomaly_rows.empty:
        flags_by_row = anomaly_rows.groupby("row_no")["rule_code"].agg(
            lambda codes: ", ".join(dict.fromkeys(codes))
        )
        anomaly_rows["detail"] = anomaly_rows.apply(
            lambda row: f"{row['rule_code']}: {row['explanation']}", axis=1
        )
        details_by_row = anomaly_rows.groupby("row_no")["detail"].agg("\n".join)
        expenses["flags"] = expenses["row_no"].map(flags_by_row).fillna("")
        expenses["flag_details"] = expenses["row_no"].map(details_by_row).fillna("")
    else:
        expenses["flag_details"] = ""

    low_confidence = expenses["confidence"].astype(float).lt(confidence_threshold)
    has_flags = expenses["flags"].ne("")
    needs_review = has_flags | low_confidence
    expenses["status"] = needs_review.map({True: "needs_review", False: "auto_approved"})
    expenses["review_details"] = ""
    for index, row in expenses[needs_review].iterrows():
        reasons = []
        if low_confidence.loc[index]:
            reasons.append(
                f"Category confidence {float(row['confidence']):.2f} is below the "
                f"selected threshold of {confidence_threshold:.2f}."
            )
        if row["flag_details"]:
            reasons.extend(str(row["flag_details"]).splitlines())
        expenses.loc[index, "review_details"] = "\n".join(reasons)

    for field in ("category", "confidence", "status", "flags"):
        profile["fields"][field] = {
            "label": {
                "category": "Suggested category",
                "confidence": "Category confidence",
                "status": "Review status",
                "flags": "Matched anomaly checks",
            }[field],
            "type": "numeric" if field == "confidence" else "text",
            "missing": int(expenses[field].isna().sum()),
            "distinct": int(expenses[field].nunique(dropna=True)),
        }
        profile["field_types"][field] = profile["fields"][field]["type"]
        profile["field_labels"][field] = profile["fields"][field]["label"]

    rule_counts = {
        rule: 0
        for rule in (
            selected_checks["enabled_rules"]
            + [
                f"CUSTOM_{rule['id']}"
                for rule in custom_rules
                if rule.get("enabled", True)
            ]
        )
    }
    if not anomaly_rows.empty:
        counts = anomaly_rows.groupby("rule_code")["row_no"].nunique()
        rule_counts.update({rule: int(counts.get(rule, 0)) for rule in rule_counts})
    review_breakdown = {
        "low_confidence_only": int((low_confidence & ~has_flags).sum()),
        "flags_only": int((has_flags & ~low_confidence).sum()),
        "both": int((has_flags & low_confidence).sum()),
        "rules": rule_counts,
    }

    if progress_callback is not None:
        progress_callback(1.0, "Processing complete.")

    return {
        "file_name": Path(file_name).name,
        "column_mapping": detected_mapping,
        "default_currency": default_currency.strip().upper() or "UNKNOWN",
        "profile": profile,
        "settings": selected_checks,
        "llm_stats": llm_stats,
        "review_breakdown": review_breakdown,
        "expenses": expenses,
        "rejected": rejected,
        "rows_received": len(source),
        "rows_processed": len(expenses),
        "rows_rejected": len(rejected),
    }
