import pandas as pd
import pytest

from custom_checks import apply_custom_checks, validate_custom_rules


def test_custom_check_matches_only_rows_satisfying_all_conditions():
    frame = pd.DataFrame(
        [
            {"txn_id": "T1", "row_no": 2, "amount": 900, "vendor": "Acme"},
            {"txn_id": "T2", "row_no": 3, "amount": 900, "vendor": "Other"},
            {"txn_id": "T3", "row_no": 4, "amount": 100, "vendor": "Acme"},
        ]
    )
    rule = {
        "id": "large-acme",
        "name": "Large Acme purchase",
        "conditions": [
            {"field": "amount", "operator": "greater_than", "value": 500},
            {"field": "vendor", "operator": "contains", "value": "acme"},
        ],
    }

    validated = validate_custom_rules(
        [rule],
        {"amount": "numeric", "vendor": "text"},
    )
    matches = apply_custom_checks(
        frame,
        validated,
        {"amount": "Amount", "vendor": "Vendor"},
    )

    assert matches["txn_id"].tolist() == ["T1"]
    assert "Amount is greater than 500.0" in matches.iloc[0]["explanation"]
    assert "Vendor contains acme" in matches.iloc[0]["explanation"]


def test_custom_check_validation_rejects_operator_for_wrong_field_type():
    with pytest.raises(ValueError, match="not supported for text field"):
        validate_custom_rules(
            [
                {
                    "id": "bad",
                    "name": "Bad check",
                    "conditions": [
                        {"field": "vendor", "operator": "greater_than", "value": 5}
                    ],
                }
            ],
            {"vendor": "text"},
        )


def test_custom_check_validation_rejects_invalid_between_range():
    with pytest.raises(ValueError, match="must not exceed"):
        validate_custom_rules(
            [
                {
                    "id": "bad-range",
                    "name": "Bad range",
                    "conditions": [
                        {
                            "field": "amount",
                            "operator": "between",
                            "value": 900,
                            "value2": 100,
                        }
                    ],
                }
            ],
            {"amount": "numeric"},
        )


def test_disabled_custom_check_does_not_match_rows():
    frame = pd.DataFrame(
        [{"txn_id": "T1", "row_no": 2, "amount": 900}]
    )
    rule = {
        "id": "disabled",
        "name": "Disabled check",
        "enabled": False,
        "conditions": [
            {"field": "amount", "operator": "greater_than", "value": 500}
        ],
    }

    matches = apply_custom_checks(
        frame,
        validate_custom_rules([rule], {"amount": "numeric"}),
    )

    assert matches.empty
