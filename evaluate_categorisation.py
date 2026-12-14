import argparse
import json
import math
import tomllib
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

from categorise import CATEGORIES, classify
from llm_categorise import categorise_with_llm, settings_from_mapping


ROOT = Path(__file__).resolve().parent
CALIBRATION_LABELS = ROOT / "data" / "accuracy_calibration.csv"
EVALUATION_LABELS = ROOT / "data" / "accuracy_evaluation.csv"
CALIBRATION_LLM_CUTOFF = 0.95
CONFIDENCE_STEPS = [round(step / 100, 2) for step in range(50, 100, 5)]
LABEL_COLUMNS = {"txn_id", "vendor", "description", "manual_category"}
LABEL_COLUMN_ORDER = ["txn_id", "vendor", "description", "manual_category"]


def load_labels(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, dtype={"txn_id": "string"})
    missing = LABEL_COLUMNS.difference(frame.columns)
    if missing:
        raise ValueError(
            f"{path.name} is missing columns: {', '.join(sorted(missing))}."
        )
    if frame.empty:
        raise ValueError(f"{path.name} contains no labeled rows.")
    if frame["txn_id"].isna().any() or frame["txn_id"].duplicated().any():
        raise ValueError(f"{path.name} must contain unique, non-empty transaction IDs.")
    frame["manual_category"] = frame["manual_category"].fillna("").astype(str).str.strip()
    if frame["manual_category"].eq("").any():
        raise ValueError(
            f"Fill every manual_category in {path.name} before scoring."
        )
    invalid = sorted(set(frame["manual_category"]).difference(CATEGORIES))
    if invalid:
        raise ValueError(
            f"{path.name} contains categories outside the allowed list: "
            + ", ".join(invalid)
            + "."
        )
    frame["vendor"] = frame["vendor"].fillna("").astype(str)
    frame["description"] = frame["description"].fillna("").astype(str)
    return frame[LABEL_COLUMN_ORDER]


def add_rule_predictions(frame: pd.DataFrame) -> pd.DataFrame:
    predictions = pd.DataFrame(
        [classify(row) for row in frame[["vendor", "description"]].to_dict("records")],
        index=frame.index,
    )
    result = pd.concat([frame.copy(), predictions], axis=1)
    result["source"] = "rules"
    return result


def apply_llm_at_threshold(
    rule_predictions: pd.DataFrame,
    llm_predictions: pd.DataFrame,
    threshold: float,
) -> pd.DataFrame:
    use_llm = (
        pd.to_numeric(rule_predictions["confidence"], errors="raise").lt(threshold)
        & llm_predictions["source"].eq("llm")
    )
    result = rule_predictions.copy()
    columns = ["category", "confidence", "reason", "model", "source"]
    result.loc[use_llm, columns] = llm_predictions.loc[use_llm, columns]
    return result


def score_predictions(
    manual_categories: pd.Series,
    predicted_categories: pd.Series,
    confidence: pd.Series,
    threshold: float,
) -> dict[str, Any]:
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("Evaluation threshold must be between 0 and 1.")
    auto_approved = pd.to_numeric(confidence, errors="raise").ge(threshold)
    approved_truth = manual_categories[auto_approved]
    approved_predictions = predicted_categories[auto_approved]
    return {
        "rows": int(len(manual_categories)),
        "accuracy": round(
            float(accuracy_score(manual_categories, predicted_categories)),
            4,
        ),
        "macro_f1": round(
            float(
                f1_score(
                    manual_categories,
                    predicted_categories,
                    labels=CATEGORIES,
                    average="macro",
                    zero_division=0,
                )
            ),
            4,
        ),
        "confidence_threshold": threshold,
        "auto_approval_rate": round(float(auto_approved.mean()), 4),
        "auto_approved_accuracy": (
            round(float(accuracy_score(approved_truth, approved_predictions)), 4)
            if not approved_truth.empty
            else None
        ),
    }


def calibration_curve(
    labels: pd.DataFrame,
    rules: pd.DataFrame,
    llm_predictions: pd.DataFrame | None = None,
) -> pd.DataFrame:
    rows = []
    for threshold in CONFIDENCE_STEPS:
        predictions = (
            apply_llm_at_threshold(rules, llm_predictions, threshold)
            if llm_predictions is not None
            else rules
        )
        metrics = score_predictions(
            labels["manual_category"],
            predictions["category"],
            predictions["confidence"],
            threshold,
        )
        rows.append(metrics)
    return pd.DataFrame(rows)


def load_local_secrets(path: Path) -> dict[str, Any]:
    try:
        values = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(
            "Create .streamlit/secrets.toml from .streamlit/secrets.toml.example "
            "before running an LLM evaluation."
        ) from error
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"Could not parse {path.name}: {error}.") from error
    return settings_from_mapping(values)


def run_evaluation(
    calibration: pd.DataFrame,
    evaluation: pd.DataFrame,
    threshold: float = 0.80,
    llm_settings: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame]:
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("Evaluation threshold must be between 0 and 1.")
    if llm_settings is not None and threshold not in CONFIDENCE_STEPS:
        raise ValueError(
            "For an LLM comparison, choose a threshold from the calibration curve "
            "(0.50 to 0.95 in 0.05 steps)."
        )
    overlap = set(calibration["txn_id"]).intersection(evaluation["txn_id"])
    if overlap:
        raise ValueError(
            "Calibration and evaluation samples must not share transaction IDs."
        )

    calibration_rules = add_rule_predictions(calibration)
    evaluation_rules = add_rule_predictions(evaluation)
    metrics: dict[str, Any] = {
        "threshold": threshold,
        "calibration": {
            "rules_only": score_predictions(
                calibration["manual_category"],
                calibration_rules["category"],
                calibration_rules["confidence"],
                threshold,
            )
        },
        "evaluation": {
            "rules_only": score_predictions(
                evaluation["manual_category"],
                evaluation_rules["category"],
                evaluation_rules["confidence"],
                threshold,
            )
        },
    }
    curve = calibration_curve(calibration, calibration_rules)
    scored_rows = evaluation_rules[
        ["txn_id", "manual_category", "category", "confidence", "reason", "model"]
    ].rename(
        columns={
            "manual_category": "actual_category",
            "category": "rules_category",
            "confidence": "rules_confidence",
            "reason": "rules_reason",
            "model": "rules_model",
        }
    )

    if llm_settings is not None:
        combined_rules = pd.concat(
            [calibration_rules, evaluation_rules],
            ignore_index=True,
        )
        llm_predictions, llm_stats = categorise_with_llm(
            combined_rules,
            threshold=CALIBRATION_LLM_CUTOFF,
            api_key=llm_settings["api_key"],
            model=llm_settings["model"],
            base_url=llm_settings["base_url"],
        )
        calibration_count = len(calibration_rules)
        calibration_llm = llm_predictions.iloc[:calibration_count].reset_index(drop=True)
        evaluation_llm = llm_predictions.iloc[calibration_count:].reset_index(drop=True)
        calibration_rules = calibration_rules.reset_index(drop=True)
        evaluation_rules = evaluation_rules.reset_index(drop=True)

        curve = calibration_curve(
            calibration.reset_index(drop=True),
            calibration_rules,
            calibration_llm,
        )
        selected_calibration = apply_llm_at_threshold(
            calibration_rules,
            calibration_llm,
            threshold,
        )
        selected_evaluation = apply_llm_at_threshold(
            evaluation_rules,
            evaluation_llm,
            threshold,
        )
        metrics["calibration"]["rules_plus_llm"] = score_predictions(
            calibration["manual_category"].reset_index(drop=True),
            selected_calibration["category"],
            selected_calibration["confidence"],
            threshold,
        )
        metrics["evaluation"]["rules_plus_llm"] = score_predictions(
            evaluation["manual_category"].reset_index(drop=True),
            selected_evaluation["category"],
            selected_evaluation["confidence"],
            threshold,
        )
        metrics["llm"] = {
            "candidate_threshold": CALIBRATION_LLM_CUTOFF,
            "pairs_sent": llm_stats["pairs_sent"],
            "rows_updated": llm_stats["rows_updated"],
            "pairs_capped": llm_stats["pairs_capped"],
            "unresolved_pairs": llm_stats["unresolved_pairs"],
            "failed_batches": len(llm_stats["failed_batches"]),
            "failure_messages": llm_stats["failed_batches"],
            "malformed_items": llm_stats["malformed_items"],
        }
        scored_rows["hybrid_category"] = selected_evaluation["category"].to_numpy()
        scored_rows["hybrid_confidence"] = selected_evaluation["confidence"].to_numpy()
        scored_rows["category_source"] = selected_evaluation["source"].to_numpy()
        scored_rows["llm_model"] = selected_evaluation["model"].to_numpy()
        curve = curve.rename(
            columns={
                "accuracy": "rules_plus_llm_accuracy",
                "macro_f1": "rules_plus_llm_macro_f1",
                "auto_approval_rate": "rules_plus_llm_auto_approval_rate",
                "auto_approved_accuracy": "rules_plus_llm_auto_approved_accuracy",
            }
        )
        rules_curve = calibration_curve(calibration, calibration_rules)
        curve["rules_accuracy"] = rules_curve["accuracy"]
        curve["rules_macro_f1"] = rules_curve["macro_f1"]
        curve["rules_auto_approval_rate"] = rules_curve["auto_approval_rate"]
        curve["rules_auto_approved_accuracy"] = rules_curve["auto_approved_accuracy"]
    else:
        scored_rows["hybrid_category"] = pd.NA
        scored_rows["hybrid_confidence"] = pd.NA
        scored_rows["category_source"] = "rules"
        scored_rows["llm_model"] = pd.NA

    return metrics, curve, scored_rows


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare rules-only and optional LLM categories on blind labels."
    )
    parser.add_argument(
        "--with-llm",
        action="store_true",
        help="Send uncertain vendor/description pairs to the configured provider.",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.80,
        help="Review threshold selected using the separate calibration sample.",
    )
    args = parser.parse_args()

    try:
        calibration = load_labels(CALIBRATION_LABELS)
        evaluation = load_labels(EVALUATION_LABELS)
        settings = (
            load_local_secrets(ROOT / ".streamlit" / "secrets.toml")
            if args.with_llm
            else None
        )
        metrics, curve, predictions = run_evaluation(
            calibration,
            evaluation,
            threshold=args.threshold,
            llm_settings=settings,
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))

    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    (reports / "category_evaluation.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )
    curve.to_csv(reports / "threshold_calibration.csv", index=False)
    predictions.to_csv(reports / "category_predictions.csv", index=False)
    print(json.dumps(metrics, indent=2))
    if args.with_llm and metrics["llm"]["failed_batches"]:
        for message in metrics["llm"]["failure_messages"]:
            print(
                f"Warning: {message} Affected rows retained rules-only predictions.",
                flush=True,
            )
    print(f"Calibration curve: {reports / 'threshold_calibration.csv'}")


if __name__ == "__main__":
    main()
