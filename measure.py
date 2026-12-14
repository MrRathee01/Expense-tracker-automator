import json
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sqlalchemy import create_engine, text


ROOT = Path(__file__).resolve().parent
engine = create_engine(f"sqlite:///{ROOT / 'expense_tracker.sqlite'}")


def main() -> None:
    truth = pd.read_csv(ROOT / "data" / "ground_truth.csv")
    with engine.connect() as connection:
        predicted = pd.read_sql(
            text(
                "SELECT e.txn_id, c.name AS predicted_category, p.confidence, e.status "
                "FROM expense e "
                "JOIN prediction p ON p.expense_id = e.expense_id "
                "JOIN category c ON c.category_id = p.category_id "
                "JOIN raw_expense re ON re.raw_id = e.raw_id "
                "WHERE re.batch_id = (SELECT MAX(batch_id) FROM batch)"
            ),
            connection,
        )
        anomalies = pd.read_sql(
            text(
                "SELECT e.txn_id, COUNT(a.anomaly_id) AS anomaly_count "
                "FROM expense e "
                "LEFT JOIN anomaly a ON a.expense_id = e.expense_id "
                "JOIN raw_expense re ON re.raw_id = e.raw_id "
                "WHERE re.batch_id = (SELECT MAX(batch_id) FROM batch) "
                "GROUP BY e.txn_id"
            ),
            connection,
        )
        batch = pd.read_sql(
            text("SELECT run_seconds FROM batch ORDER BY batch_id DESC LIMIT 1"),
            connection,
        )

    merged = truth.merge(predicted, on="txn_id", how="inner")
    accuracy = accuracy_score(merged["true_category"], merged["predicted_category"])
    report = classification_report(
        merged["true_category"],
        merged["predicted_category"],
        output_dict=True,
        zero_division=0,
    )
    labels = sorted(set(truth["true_category"]) | set(predicted["predicted_category"]))
    matrix = confusion_matrix(
        merged["true_category"],
        merged["predicted_category"],
        labels=labels,
    )

    auto = merged[merged["status"] == "auto_approved"]
    anomaly_merged = truth.merge(anomalies, on="txn_id", how="left")
    anomaly_merged["predicted_anomaly"] = anomaly_merged["anomaly_count"].fillna(0) > 0
    anomaly_merged["true_anomaly"] = anomaly_merged["planted_anomaly"].fillna("") != ""
    true_positive = int((anomaly_merged["true_anomaly"] & anomaly_merged["predicted_anomaly"]).sum())
    false_positive = int((~anomaly_merged["true_anomaly"] & anomaly_merged["predicted_anomaly"]).sum())
    false_negative = int((anomaly_merged["true_anomaly"] & ~anomaly_merged["predicted_anomaly"]).sum())
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0

    metrics = {
        "evaluated_rows": len(merged),
        "accuracy": round(accuracy, 4),
        "macro_f1": round(report["macro avg"]["f1-score"], 4),
        "auto_approval_rate": round((merged["status"] == "auto_approved").mean(), 4),
        "auto_approved_accuracy": round(
            accuracy_score(auto["true_category"], auto["predicted_category"]),
            4,
        ) if not auto.empty else None,
        "anomaly_precision": round(precision, 4),
        "anomaly_recall": round(recall, 4),
        "latest_run_seconds": float(batch.iloc[0]["run_seconds"]) if not batch.empty else None,
    }

    output_dir = ROOT / "reports"
    output_dir.mkdir(exist_ok=True)
    (output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    pd.DataFrame(matrix, index=labels, columns=labels).to_csv(
        output_dir / "confusion_matrix.csv"
    )
    pd.DataFrame(report).transpose().to_csv(output_dir / "classification_report.csv")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
