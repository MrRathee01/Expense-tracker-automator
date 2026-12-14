from pathlib import Path
from io import BytesIO

import pandas as pd
import pytest

from clean import REQUIRED_COLUMNS
from session_upload import process_upload, profile_upload, read_uploaded_frame


def sample_frame() -> pd.DataFrame:
    return pd.DataFrame([
        {
            "txn_id": "U001",
            "txn_date": "2026-01-05",
            "employee_id": "E001",
            "department": "Engineering",
            "vendor": "Microsoft",
            "description": "annual subscription",
            "amount": "INR 1,200.00",
            "currency": "INR",
            "payment_mode": "Corporate Card",
            "receipt_no": "R001",
        },
        {
            "txn_id": "U002",
            "txn_date": "2026-01-06",
            "employee_id": "E002",
            "department": "Operations",
            "vendor": "Unlisted Shop",
            "description": "miscellaneous purchase",
            "amount": "350",
            "currency": "INR",
            "payment_mode": "UPI",
            "receipt_no": "R002",
        },
    ])


def test_process_upload_cleans_and_routes_rows_in_memory():
    content = sample_frame().to_csv(index=False).encode("utf-8")

    result = process_upload("expenses.csv", content)

    assert result["rows_received"] == 2
    assert result["rows_processed"] == 2
    assert result["rows_rejected"] == 0
    assert result["expenses"].loc[0, "amount"] == 1200
    assert result["expenses"].loc[0, "category"] == "Software"
    assert result["expenses"].loc[0, "status"] == "auto_approved"
    assert result["expenses"].loc[1, "status"] == "needs_review"


def test_upload_checks_can_be_changed_and_review_reasons_are_explained():
    content = pd.DataFrame(
        {
            "Transaction Date": ["2026-01-03"],
            "Merchant": ["Unlisted Merchant"],
            "Total Amount": ["990"],
            "Receipt Number": [""],
            "Description": ["qzxv unrecognized"],
        }
    ).to_csv(index=False).encode("utf-8")

    result = process_upload(
        "expenses.csv",
        content,
        checks={
            "confidence_threshold": 0.8,
            "enabled_rules": ["JUST_BELOW_APPROVAL_LIMIT"],
            "approval_limit": 1000,
            "z_score_threshold": 3,
            "missing_receipt_limit": 5000,
        },
    )

    expense = result["expenses"].iloc[0]
    assert expense["flags"] == "JUST_BELOW_APPROVAL_LIMIT"
    assert "Category confidence 0.55 is below" in expense["review_details"]
    assert "approval limit of 1,000.00" in expense["review_details"]
    assert result["review_breakdown"] == {
        "low_confidence_only": 0,
        "flags_only": 0,
        "both": 1,
        "rules": {"JUST_BELOW_APPROVAL_LIMIT": 1},
    }


def test_upload_can_disable_all_review_triggers():
    content = sample_frame().to_csv(index=False).encode("utf-8")

    result = process_upload(
        "expenses.csv",
        content,
        checks={"confidence_threshold": 0.0, "enabled_rules": []},
    )

    assert result["expenses"]["status"].tolist() == ["auto_approved", "auto_approved"]
    assert result["review_breakdown"]["low_confidence_only"] == 0
    assert result["review_breakdown"]["flags_only"] == 0
    assert result["review_breakdown"]["both"] == 0


def test_upload_applies_opted_in_llm_results_before_review_routing(monkeypatch):
    def fake_categorise(expenses, threshold, api_key, model, base_url):
        assert threshold == 0.8
        assert api_key == "test-key"
        assert model == "test-model"
        updated = expenses.copy()
        updated.loc[1, "category"] = "Office Supplies"
        updated.loc[1, "confidence"] = 0.91
        updated.loc[1, "reason"] = "mock provider result"
        updated.loc[1, "model"] = model
        updated.loc[1, "source"] = "llm"
        return updated, {
            "rows_updated": 1,
            "pairs_sent": 1,
            "pairs_capped": 0,
            "unresolved_pairs": 0,
            "rows_still_low_confidence": 0,
            "malformed_items": 0,
            "missing_answers": 0,
            "failed_batches": [],
        }

    monkeypatch.setattr("session_upload.categorise_with_llm", fake_categorise)
    content = sample_frame().to_csv(index=False).encode("utf-8")

    result = process_upload(
        "expenses.csv",
        content,
        checks={
            "use_ai": True,
            "confidence_threshold": 0.8,
            "enabled_rules": [],
        },
        llm_settings={
            "LLM_API_KEY": "test-key",
            "LLM_MODEL": "test-model",
        },
    )

    expense = result["expenses"].iloc[1]
    assert expense["category"] == "Office Supplies"
    assert expense["status"] == "auto_approved"
    assert expense["source"] == "llm"
    assert result["settings"]["use_ai"] is True
    assert result["llm_stats"]["rows_updated"] == 1


def test_upload_runs_custom_checks_against_unmapped_source_columns():
    content = pd.DataFrame(
        {
            "Total Amount": ["bad", "900", "100"],
            "Opaque Label 47": ["Rejected", "Operations", "Engineering"],
        }
    ).to_csv(index=False).encode("utf-8")

    result = process_upload(
        "expenses.csv",
        content,
        checks={
            "confidence_threshold": 0.0,
            "enabled_rules": [],
            "custom_rules": [
                {
                    "id": "operations",
                    "name": "Operations expenses",
                    "conditions": [
                        {
                            "field": "source::Opaque Label 47",
                            "operator": "equals",
                            "value": "Operations",
                        }
                    ],
                }
            ],
        },
    )

    expense = result["expenses"].iloc[0]
    assert result["rows_rejected"] == 1
    assert expense["source::Opaque Label 47"] == "Operations"
    assert expense["flags"] == "CUSTOM_operations"
    assert "Custom check 'Operations expenses' matched" in expense["review_details"]
    assert result["review_breakdown"]["rules"]["CUSTOM_operations"] == 1


def test_upload_processing_reports_monotonic_progress_and_completion():
    progress = []
    content = sample_frame().to_csv(index=False).encode("utf-8")

    process_upload(
        "expenses.csv",
        content,
        progress_callback=lambda fraction, message: progress.append((fraction, message)),
    )

    fractions = [fraction for fraction, _ in progress]
    assert fractions[0] == 0.01
    assert fractions[-1] == 1.0
    assert fractions == sorted(fractions)
    assert any("Cleaning and validating rows" in message for _, message in progress)
    assert any("Categorising rows" in message for _, message in progress)


def test_profile_marks_checks_unavailable_without_required_mapped_columns():
    source = pd.DataFrame({"Amount Paid": ["100"], "Merchant": ["Store"]})
    profile = profile_upload(
        source,
        {
            "amount": "Amount Paid",
            "vendor": "Merchant",
            "txn_date": None,
            "employee_id": None,
            "receipt_no": None,
        },
    )

    assert profile["checks"]["JUST_BELOW_APPROVAL_LIMIT"]["available"]
    assert not profile["checks"]["DUPLICATE"]["available"]
    assert "date" in profile["checks"]["WEEKEND_CLAIM"]["reason"]


def test_profile_marks_mapped_but_empty_date_column_unusable():
    source = pd.DataFrame({"Amount Paid": ["100"], "Date": [""]})
    profile = profile_upload(
        source,
        {"amount": "Amount Paid", "txn_date": "Date"},
    )

    assert not profile["checks"]["WEEKEND_CLAIM"]["available"]
    assert "usable mapped date" in profile["checks"]["WEEKEND_CLAIM"]["reason"]


def test_confidence_equal_to_threshold_does_not_trigger_review():
    content = pd.DataFrame(
        {"Total Amount": ["100"], "Description": ["qzxv unrecognized"]}
    ).to_csv(index=False).encode("utf-8")

    result = process_upload(
        "expenses.csv",
        content,
        checks={"confidence_threshold": 0.55, "enabled_rules": []},
    )

    assert result["expenses"].loc[0, "confidence"] == 0.55
    assert result["expenses"].loc[0, "status"] == "auto_approved"


def test_upload_accepts_alternative_headers_and_missing_optional_fields():
    fixture_path = Path(__file__).parent / "fixtures" / "expense_upload_aliases.csv"
    content = fixture_path.read_bytes()

    result = process_upload("expenses.csv", content)

    assert result["rows_processed"] == 1
    assert result["expenses"].loc[0, "vendor"] == "Corner Shop"
    assert result["expenses"].loc[0, "department"] == "Unspecified"


def test_upload_can_use_a_manual_amount_column_mapping():
    content = pd.DataFrame({"Posted": ["2026-03-01"], "Net": ["420"]}).to_csv(index=False).encode("utf-8")

    result = process_upload(
        "expenses.csv",
        content,
        {"amount": "Net", "txn_date": "Posted"},
    )

    assert result["expenses"].loc[0, "amount"] == 420
    assert result["expenses"].loc[0, "txn_date"] == "2026-03-01"


def test_upload_detects_semicolon_separated_csv():
    content = pd.DataFrame({"Total Amount": ["420"]}).to_csv(index=False, sep=";").encode("utf-8")

    result = process_upload("expenses.csv", content)

    assert result["rows_processed"] == 1
    assert result["expenses"].loc[0, "amount"] == 420


def test_upload_without_amount_reports_the_remaining_requirement():
    content = pd.DataFrame({"Posted": ["2026-03-01"]}).to_csv(index=False).encode("utf-8")

    with pytest.raises(ValueError, match="amount column"):
        process_upload("expenses.csv", content)


def test_missing_optional_date_and_vendor_do_not_create_duplicate_flags():
    content = pd.DataFrame({"Amount Paid": ["6000", "6000"]}).to_csv(index=False).encode("utf-8")

    result = process_upload("expenses.csv", content)

    assert result["rows_processed"] == 2
    assert result["expenses"]["txn_date"].tolist() == ["", ""]
    assert not result["expenses"]["flags"].str.contains("DUPLICATE").any()
    assert not result["expenses"]["flags"].str.contains("MISSING_RECEIPT").any()


def test_minimal_amount_only_file_is_accepted():
    fixture_path = Path(__file__).parent / "fixtures" / "expense_upload_minimal.csv"

    result = process_upload("minimal.csv", fixture_path.read_bytes())

    assert result["rows_processed"] == 1
    assert result["expenses"].loc[0, "txn_date"] == ""
    assert result["expenses"].loc[0, "currency"] == "INR"
    assert result["column_mapping"]["amount"] == "Amount Paid"
    assert result["expenses"].loc[0, "amount"] == 6000
    assert result["expenses"].loc[0, "status"] == "needs_review"
    assert result["settings"]["enabled_rules"] == [
        "AMOUNT_Z_SCORE",
        "JUST_BELOW_APPROVAL_LIMIT",
    ]


def test_upload_can_set_default_currency_when_source_has_no_currency_column():
    fixture_path = Path(__file__).parent / "fixtures" / "expense_upload_minimal.csv"

    result = process_upload("minimal.csv", fixture_path.read_bytes(), default_currency="USD")

    assert result["expenses"].loc[0, "currency"] == "USD"


def test_read_uploaded_frame_rejects_unsupported_extension():
    with pytest.raises(ValueError, match="Upload a .csv or .xlsx"):
        read_uploaded_frame("expenses.xls", b"not supported")


def test_read_uploaded_frame_reports_unreadable_excel():
    with pytest.raises(ValueError, match="file could not be read"):
        read_uploaded_frame("expenses.xlsx", b"not an Excel workbook")


def test_read_uploaded_frame_accepts_excel_bytes():
    workbook = BytesIO()
    sample_frame()[REQUIRED_COLUMNS].to_excel(workbook, index=False)

    result = read_uploaded_frame("expenses.xlsx", workbook.getvalue())

    assert len(result) == 2
    assert result["txn_id"].tolist() == ["U001", "U002"]


def test_processing_two_uploads_keeps_results_separate():
    content = sample_frame().to_csv(index=False).encode("utf-8")

    first = process_upload("first.csv", content)
    second = process_upload("second.csv", content)
    first["expenses"].loc[0, "status"] = "approved"

    assert second["expenses"].loc[0, "status"] == "auto_approved"
