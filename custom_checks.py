import math
import re
from typing import Callable

import pandas as pd


OPERATOR_LABELS = {
    "text": {
        "equals": "is",
        "not_equals": "is not",
        "contains": "contains",
        "not_contains": "does not contain",
        "is_missing": "is missing",
        "is_not_missing": "is present",
    },
    "numeric": {
        "equals": "equals",
        "not_equals": "does not equal",
        "greater_than": "is greater than",
        "less_than": "is less than",
        "between": "is between",
        "is_missing": "is missing",
        "is_not_missing": "is present",
    },
    "date": {
        "equals": "is on",
        "before": "is before",
        "after": "is after",
        "between": "is between",
        "is_missing": "is missing",
        "is_not_missing": "is present",
    },
}


def infer_field_type(values: pd.Series) -> str:
    non_missing = values.dropna()
    if non_missing.empty:
        return "text"
    if pd.api.types.is_numeric_dtype(values):
        return "numeric"

    text_values = non_missing.astype(str).str.strip()
    text_values = text_values[text_values.ne("")]
    if text_values.empty:
        return "text"

    numeric = pd.to_numeric(text_values, errors="coerce")
    if numeric.notna().mean() >= 0.8:
        return "numeric"

    dates = pd.to_datetime(text_values, errors="coerce", format="mixed")
    if dates.notna().mean() >= 0.8:
        return "date"
    return "text"


def validate_custom_rules(
    rules: list[dict],
    field_types: dict[str, str],
) -> list[dict]:
    validated = []
    seen_names = set()
    seen_ids = set()

    for rule in rules:
        name = str(rule.get("name", "")).strip()
        rule_id = str(rule.get("id", "")).strip()
        conditions = rule.get("conditions")
        if not name or not rule_id or not isinstance(conditions, list) or not conditions:
            raise ValueError("Each custom check needs a name, an ID, and at least one condition.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", rule_id):
            raise ValueError("Custom check IDs may contain only letters, numbers, underscores, and hyphens.")
        if name.casefold() in seen_names or rule_id in seen_ids:
            raise ValueError("Custom check names and IDs must be unique.")
        if len(conditions) > 3:
            raise ValueError("A custom check can contain at most three AND conditions.")
        seen_names.add(name.casefold())
        seen_ids.add(rule_id)

        checked_conditions = []
        for condition in conditions:
            field = condition.get("field")
            field_type = field_types.get(field)
            operator = condition.get("operator")
            if field_type not in OPERATOR_LABELS:
                raise ValueError(f"Custom check field '{field}' is not available.")
            if operator not in OPERATOR_LABELS[field_type]:
                raise ValueError(
                    f"Operator '{operator}' is not supported for {field_type} field '{field}'."
                )

            checked = {"field": field, "field_type": field_type, "operator": operator}
            if operator not in {"is_missing", "is_not_missing"}:
                value = condition.get("value")
                if field_type == "numeric":
                    try:
                        value = float(value)
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f"Check value for '{field}' must be numeric.") from exc
                    if not math.isfinite(value):
                        raise ValueError(f"Check value for '{field}' must be a finite number.")
                elif field_type == "date":
                    try:
                        value = pd.Timestamp(value).date().isoformat()
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f"Check value for '{field}' must be a valid date.") from exc
                else:
                    value = str(value).strip()
                    if not value:
                        raise ValueError(f"Check value for '{field}' cannot be blank.")
                checked["value"] = value

                if operator == "between":
                    value2 = condition.get("value2")
                    if field_type == "numeric":
                        try:
                            value2 = float(value2)
                        except (TypeError, ValueError) as exc:
                            raise ValueError(f"Second check value for '{field}' must be numeric.") from exc
                        if not math.isfinite(value2):
                            raise ValueError(f"Second check value for '{field}' must be finite.")
                    else:
                        try:
                            value2 = pd.Timestamp(value2).date().isoformat()
                        except (TypeError, ValueError) as exc:
                            raise ValueError(f"Second check value for '{field}' must be a valid date.") from exc
                    if value > value2:
                        raise ValueError(f"The first check value for '{field}' must not exceed the second.")
                    checked["value2"] = value2
            checked_conditions.append(checked)

        validated.append(
            {
                "id": rule_id,
                "name": name,
                "conditions": checked_conditions,
                "enabled": bool(rule.get("enabled", True)),
            }
        )
    return validated


def _condition_mask(values: pd.Series, condition: dict) -> pd.Series:
    operator = condition["operator"]
    missing = values.isna()
    if values.dtype == object or pd.api.types.is_string_dtype(values.dtype):
        missing = missing | values.astype("string").str.strip().eq("").fillna(False)
    if operator == "is_missing":
        return missing
    if operator == "is_not_missing":
        return ~missing

    field_type = condition["field_type"]
    if field_type == "numeric":
        comparable = pd.to_numeric(values, errors="coerce")
        first = float(condition["value"])
        if operator == "equals":
            return comparable.eq(first)
        if operator == "not_equals":
            return comparable.ne(first) & comparable.notna()
        if operator == "greater_than":
            return comparable.gt(first)
        if operator == "less_than":
            return comparable.lt(first)
        if operator == "between":
            return comparable.between(first, float(condition["value2"]), inclusive="both")
    elif field_type == "date":
        comparable = pd.to_datetime(values, errors="coerce", format="mixed").dt.normalize()
        first = pd.Timestamp(condition["value"])
        if operator == "equals":
            return comparable.eq(first)
        if operator == "before":
            return comparable.lt(first)
        if operator == "after":
            return comparable.gt(first)
        if operator == "between":
            return comparable.between(
                first, pd.Timestamp(condition["value2"]), inclusive="both"
            )
    else:
        comparable = values.astype("string").str.casefold()
        first = str(condition["value"]).casefold()
        if operator == "equals":
            return comparable.eq(first).fillna(False)
        if operator == "not_equals":
            return comparable.ne(first).fillna(False)
        if operator == "contains":
            return comparable.str.contains(first, regex=False, na=False)
        if operator == "not_contains":
            return ~comparable.str.contains(first, regex=False, na=False) & ~missing
    return pd.Series(False, index=values.index)


def _describe_condition(
    row: pd.Series,
    condition: dict,
    field_labels: dict[str, str],
) -> str:
    field = condition["field"]
    operator = condition["operator"]
    label = field_labels.get(field, field)
    observed = row[field]
    if pd.isna(observed) or (isinstance(observed, str) and not observed.strip()):
        observed_text = "blank"
    else:
        observed_text = str(observed)

    if operator in {"is_missing", "is_not_missing"}:
        return f"{label} {OPERATOR_LABELS[condition['field_type']][operator]} (observed: {observed_text})"
    if operator == "between":
        expected = f"{condition['value']} and {condition['value2']}"
    else:
        expected = str(condition["value"])
    return (
        f"{label} {OPERATOR_LABELS[condition['field_type']][operator]} {expected} "
        f"(observed: {observed_text})"
    )


def apply_custom_checks(
    expenses: pd.DataFrame,
    rules: list[dict],
    field_labels: dict[str, str] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
    batch_size: int = 500,
) -> pd.DataFrame:
    rules = [rule for rule in rules if rule.get("enabled", True)]
    if not rules:
        return pd.DataFrame(
            columns=["txn_id", "row_no", "rule_code", "severity", "explanation"]
        )

    labels = field_labels or {}
    events = []
    total = len(expenses)
    for start in range(0, total, batch_size):
        batch = expenses.iloc[start : start + batch_size]
        for rule in rules:
            matches = pd.Series(True, index=batch.index)
            for condition in rule["conditions"]:
                matches &= _condition_mask(batch[condition["field"]], condition)
            matched_rows = batch[matches]
            for _, row in matched_rows.iterrows():
                evidence = "; ".join(
                    _describe_condition(row, condition, labels)
                    for condition in rule["conditions"]
                )
                events.append(
                    {
                        "txn_id": str(row["txn_id"]),
                        "row_no": int(row["row_no"]),
                        "rule_code": f"CUSTOM_{rule['id']}",
                        "severity": "medium",
                        "explanation": f"Custom check '{rule['name']}' matched: {evidence}.",
                    }
                )
        if progress_callback is not None:
            progress_callback(min(start + batch_size, total), total)

    return pd.DataFrame(
        events,
        columns=["txn_id", "row_no", "rule_code", "severity", "explanation"],
    )
