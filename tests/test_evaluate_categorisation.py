import pandas as pd
import pytest

from evaluate_categorisation import (
    add_rule_predictions,
    apply_llm_at_threshold,
    load_labels,
    run_evaluation,
    score_predictions,
)
from prepare_accuracy_samples import create_samples


def labelled_frame(rows):
    return pd.DataFrame(
        [
            {
                "txn_id": f"T{index}",
                "vendor": vendor,
                "description": description,
                "manual_category": actual,
            }
            for index, (vendor, description, actual) in enumerate(rows)
        ]
    )


def test_accuracy_samples_are_reproducible_disjoint_and_blinded():
    source = pd.DataFrame(
        {
            "txn_id": [f"T{index}" for index in range(10)],
            "vendor": [f"Vendor {index}" for index in range(10)],
            "description": [f"Item {index}" for index in range(10)],
            "amount": [index + 1 for index in range(10)],
            "true_category": ["Travel"] * 10,
        }
    )

    calibration, evaluation = create_samples(
        source,
        calibration_size=3,
        evaluation_size=5,
        seed=17,
    )
    repeat_calibration, repeat_evaluation = create_samples(
        source,
        calibration_size=3,
        evaluation_size=5,
        seed=17,
    )

    assert calibration.equals(repeat_calibration)
    assert evaluation.equals(repeat_evaluation)
    assert set(calibration["txn_id"]).isdisjoint(evaluation["txn_id"])
    assert calibration["manual_category"].eq("").all()
    assert "true_category" not in calibration.columns


def test_label_loader_requires_every_manual_label(tmp_path):
    labels_path = tmp_path / "labels.csv"
    pd.DataFrame(
        [
            {
                "txn_id": "T1",
                "vendor": "Vendor",
                "description": "Description",
                "manual_category": "",
            }
        ]
    ).to_csv(labels_path, index=False)

    with pytest.raises(ValueError, match="Fill every manual_category"):
        load_labels(labels_path)


def test_threshold_applies_llm_only_to_low_confidence_rows():
    labels = labelled_frame(
        [
            ("Microsoft", "annual subscription", "Software"),
            ("Unknown shop", "miscellaneous purchase", "Other"),
        ]
    )
    rules = add_rule_predictions(labels)
    llm = rules.copy()
    llm["source"] = ["llm", "llm"]
    llm.loc[0, "category"] = "Travel"
    llm.loc[0, "confidence"] = 0.9
    llm.loc[1, "category"] = "Office Supplies"
    llm.loc[1, "confidence"] = 0.9

    result = apply_llm_at_threshold(rules, llm, 0.8)

    assert result["category"].tolist() == ["Software", "Office Supplies"]
    assert result["source"].tolist() == ["rules", "llm"]


def test_score_reports_accuracy_f1_and_review_coverage():
    actual = pd.Series(["Software", "Travel"])
    predicted = pd.Series(["Software", "Meals"])
    confidence = pd.Series([0.95, 0.55])

    metrics = score_predictions(actual, predicted, confidence, 0.8)

    assert metrics["accuracy"] == 0.5
    assert metrics["auto_approval_rate"] == 0.5
    assert metrics["auto_approved_accuracy"] == 1.0
    assert 0 < metrics["macro_f1"] < 1


def test_run_evaluation_compares_rules_and_hybrid_on_identical_rows(monkeypatch):
    calibration = labelled_frame(
        [("Unknown shop", "miscellaneous purchase", "Travel")]
    )
    evaluation = labelled_frame(
        [("Unlisted merchant", "misc purchase", "Travel")]
    )
    evaluation.loc[0, "txn_id"] = "T-test-evaluation"

    def fake_llm(frame, threshold, api_key, model, base_url):
        assert threshold == 0.95
        assert len(frame) == len(calibration) + len(evaluation)
        result = frame.copy()
        result["category"] = "Travel"
        result["confidence"] = 0.9
        result["source"] = "llm"
        result["model"] = model
        return result, {
            "pairs_sent": len(frame),
            "rows_updated": len(frame),
            "pairs_capped": 0,
            "unresolved_pairs": 0,
            "failed_batches": [],
            "malformed_items": 0,
        }

    monkeypatch.setattr("evaluate_categorisation.categorise_with_llm", fake_llm)
    metrics, curve, predictions = run_evaluation(
        calibration,
        evaluation,
        threshold=0.8,
        llm_settings={
            "api_key": "test-key",
            "model": "test-model",
            "base_url": None,
        },
    )

    assert metrics["evaluation"]["rules_only"]["rows"] == 1
    assert metrics["evaluation"]["rules_plus_llm"]["rows"] == 1
    assert predictions.loc[0, "hybrid_category"] == "Travel"
    assert predictions.loc[0, "category_source"] == "llm"
    assert curve.loc[curve["confidence_threshold"] == 0.8, "rules_plus_llm_accuracy"].iloc[0] == 1


def test_llm_evaluation_threshold_must_be_in_calibration_grid():
    sample = labelled_frame([("Vendor", "description", "Other")])

    with pytest.raises(ValueError, match="calibration curve"):
        run_evaluation(
            sample,
            sample,
            threshold=0.81,
            llm_settings={"api_key": "key", "model": "model", "base_url": None},
        )


def test_calibration_and_evaluation_rows_must_be_disjoint():
    sample = labelled_frame([("Vendor", "description", "Other")])

    with pytest.raises(ValueError, match="must not share transaction IDs"):
        run_evaluation(sample, sample, threshold=0.8)
