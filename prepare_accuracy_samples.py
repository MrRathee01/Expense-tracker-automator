import argparse
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "data" / "messy_expenses.xlsx"
CALIBRATION_SAMPLE = ROOT / "data" / "accuracy_calibration.csv"
EVALUATION_SAMPLE = ROOT / "data" / "accuracy_evaluation.csv"
LABEL_COLUMNS = ["txn_id", "vendor", "description", "manual_category"]


def create_samples(
    source: pd.DataFrame,
    calibration_size: int = 40,
    evaluation_size: int = 160,
    seed: int = 2026,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    required = {"txn_id", "vendor", "description"}
    missing = required.difference(source.columns)
    if missing:
        raise ValueError(
            "The source workbook is missing columns: " + ", ".join(sorted(missing)) + "."
        )
    if calibration_size < 1 or evaluation_size < 1:
        raise ValueError("Calibration and evaluation sample sizes must be positive.")
    if source["txn_id"].duplicated().any():
        raise ValueError("The source workbook must have unique transaction IDs.")
    total = calibration_size + evaluation_size
    if total > len(source):
        raise ValueError(
            f"Requested {total} rows, but the source has only {len(source)}."
        )

    sample = source.sample(n=total, random_state=seed).reset_index(drop=True)
    sample = sample[["txn_id", "vendor", "description"]].copy()
    sample["vendor"] = sample["vendor"].fillna("").astype(str).str.strip()
    sample["description"] = sample["description"].fillna("").astype(str).str.strip()
    sample["manual_category"] = ""
    calibration = sample.iloc[:calibration_size].reset_index(drop=True)
    evaluation = sample.iloc[calibration_size:].reset_index(drop=True)
    return calibration[LABEL_COLUMNS], evaluation[LABEL_COLUMNS]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create separate, prediction-free category-labeling worksheets."
    )
    parser.add_argument("--calibration-size", type=int, default=40)
    parser.add_argument("--evaluation-size", type=int, default=160)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing local label templates.",
    )
    args = parser.parse_args()

    if not args.overwrite and (
        CALIBRATION_SAMPLE.exists() or EVALUATION_SAMPLE.exists()
    ):
        parser.error(
            "A label template already exists. Keep your annotations, or pass --overwrite "
            "only if you intentionally want to replace them."
        )
    try:
        calibration, evaluation = create_samples(
            pd.read_excel(SOURCE),
            calibration_size=args.calibration_size,
            evaluation_size=args.evaluation_size,
            seed=args.seed,
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))

    calibration.to_csv(CALIBRATION_SAMPLE, index=False)
    evaluation.to_csv(EVALUATION_SAMPLE, index=False)
    print(
        f"Created {len(calibration)} calibration and {len(evaluation)} evaluation "
        "rows with blank manual_category fields."
    )
    print("Label both files without viewing model predictions.")


if __name__ == "__main__":
    main()
