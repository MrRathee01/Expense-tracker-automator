import pandas as pd

from clean import (
    canonical_vendor,
    clean_frame,
    normalize_expense_columns,
    parse_amount,
    parse_date,
    validate_columns,
)


def test_parse_date_accepts_supported_values():
    assert parse_date("2026-01-31") == "2026-01-31"


def test_parse_amount_removes_currency_and_commas():
    assert parse_amount("INR 1,234.50") == 1234.5


def test_canonical_vendor_matches_variant():
    assert canonical_vendor("uber india") == "Uber"


def test_missing_optional_columns_get_safe_defaults():
    frame = pd.DataFrame({"Total Amount": ["1200"]})

    cleaned, rejected = clean_frame(frame)

    assert rejected.empty
    assert cleaned.loc[0, "txn_id"] == "ROW-000001"
    assert cleaned.loc[0, "txn_date"] == ""
    assert cleaned.loc[0, "vendor"] == "Unknown Vendor"
    assert cleaned.loc[0, "department"] == "Unspecified"
    assert cleaned.loc[0, "currency"] == "INR"


def test_common_alternative_headers_are_mapped():
    frame = pd.DataFrame({
        "Transaction Date": ["2026-03-01"],
        "Merchant Name": ["Corner Shop"],
        "Total Amount": ["875"],
    })

    normalized, mapping = normalize_expense_columns(frame)

    assert mapping["txn_date"] == "Transaction Date"
    assert mapping["vendor"] == "Merchant Name"
    assert mapping["amount"] == "Total Amount"
    assert normalized.loc[0, "amount"] == "875"


def test_amount_column_is_the_only_required_field():
    try:
        validate_columns(pd.DataFrame({"Transaction Date": ["2026-01-01"]}))
    except ValueError as exc:
        assert "amount column" in str(exc)
    else:
        raise AssertionError("An amount field is needed for spending totals")
