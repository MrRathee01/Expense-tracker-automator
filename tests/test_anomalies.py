import pandas as pd

from anomalies import detect_anomalies


def test_duplicate_rule_fires():
    frame = pd.DataFrame([
        {
            "txn_id": "T1",
            "txn_date": "2026-01-01",
            "vendor": "Uber",
            "amount": 500,
            "employee_id": "E001",
            "category": "Travel",
            "receipt_no": "R1",
        },
        {
            "txn_id": "T2",
            "txn_date": "2026-01-01",
            "vendor": "Uber",
            "amount": 500,
            "employee_id": "E001",
            "category": "Travel",
            "receipt_no": "R2",
        },
    ])
    flags = detect_anomalies(frame)
    assert "DUPLICATE" in flags["rule_code"].tolist()
    duplicate = flags[flags["rule_code"] == "DUPLICATE"].iloc[0]
    assert "same date, vendor, amount, and employee" in duplicate["explanation"]


def test_enabled_rules_and_custom_approval_limit_are_respected():
    frame = pd.DataFrame([
        {
            "txn_id": "T1",
            "txn_date": "2026-01-03",
            "vendor": "Cafe",
            "amount": 990,
            "employee_id": "E001",
            "category": "Meals",
            "receipt_no": "",
        }
    ])

    flags = detect_anomalies(
        frame,
        enabled_rules={"JUST_BELOW_APPROVAL_LIMIT"},
        approval_limit=1000,
    )

    assert flags["rule_code"].tolist() == ["JUST_BELOW_APPROVAL_LIMIT"]
    assert "approval limit of 1,000.00" in flags.iloc[0]["explanation"]


def test_disabled_rules_return_no_anomalies():
    frame = pd.DataFrame([
        {
            "txn_id": "T1",
            "txn_date": "2026-01-03",
            "vendor": "Cafe",
            "amount": 6000,
            "employee_id": "E001",
            "category": "Meals",
            "receipt_no": "",
        }
    ])

    flags = detect_anomalies(frame, enabled_rules=set())

    assert flags.empty
