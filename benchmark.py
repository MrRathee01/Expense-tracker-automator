import argparse
import json
import math
from pathlib import Path

from sqlalchemy import create_engine, text


ROOT = Path(__file__).resolve().parent


def calculate_benchmark(
    *,
    batch_id: int,
    file_name: str,
    manual_rows: int,
    manual_seconds: float,
    automated_rows: int,
    pipeline_seconds: float,
    review_seconds: float,
) -> dict:
    if automated_rows != manual_rows:
        raise ValueError(
            f"Cannot compare different row counts: manual={manual_rows}, "
            f"automated={automated_rows}."
        )
    if manual_rows != 100:
        raise ValueError("The benchmark is defined for exactly 100 rows.")
    timings = {
        "manual time": manual_seconds,
        "pipeline time": pipeline_seconds,
        "review time": review_seconds,
    }
    for label, value in timings.items():
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{label.capitalize()} must be a finite, non-negative number.")
    if manual_seconds == 0:
        raise ValueError("Manual time must be greater than zero.")

    automated_total = pipeline_seconds + review_seconds
    return {
        "batch_id": batch_id,
        "file_name": file_name,
        "sample_rows": manual_rows,
        "manual_seconds": round(manual_seconds, 3),
        "pipeline_seconds": round(pipeline_seconds, 3),
        "review_seconds": round(review_seconds, 3),
        "automated_total_seconds": round(automated_total, 3),
        "time_saved_percent": round(
            ((manual_seconds - automated_total) / manual_seconds) * 100,
            2,
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare manual and automated handling of the same 100 rows."
    )
    parser.add_argument("--batch-id", type=int, required=True, help="Pipeline batch ID to compare")
    parser.add_argument("--manual-rows", type=int, required=True, help="Rows manually processed")
    parser.add_argument(
        "--manual-seconds",
        type=float,
        required=True,
        help="Manual time for cleaning, categorising, and checking the same rows",
    )
    parser.add_argument(
        "--review-seconds",
        type=float,
        required=True,
        help="Human review time for the automated run",
    )
    args = parser.parse_args()

    engine = create_engine(f"sqlite:///{ROOT / 'expense_tracker.sqlite'}")
    try:
        with engine.connect() as connection:
            batch = connection.execute(
                text(
                    "SELECT file_name, row_count, run_seconds "
                    "FROM batch WHERE batch_id = :batch_id"
                ),
                {"batch_id": args.batch_id},
            ).mappings().one_or_none()
    finally:
        engine.dispose()

    if batch is None:
        parser.error(f"No pipeline batch found with ID {args.batch_id}.")
    try:
        result = calculate_benchmark(
            batch_id=args.batch_id,
            file_name=str(batch["file_name"]),
            manual_rows=args.manual_rows,
            manual_seconds=args.manual_seconds,
            automated_rows=int(batch["row_count"]),
            pipeline_seconds=float(batch["run_seconds"]),
            review_seconds=args.review_seconds,
        )
    except ValueError as error:
        parser.error(str(error))

    output_dir = ROOT / "reports"
    output_dir.mkdir(exist_ok=True)
    (output_dir / "timing.json").write_text(
        json.dumps(result, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
