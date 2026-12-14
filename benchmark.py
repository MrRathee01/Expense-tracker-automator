import argparse
import json
from pathlib import Path

from sqlalchemy import create_engine, text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manual-seconds", type=float, required=True, help="Time for 100 rows checked by hand")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    engine = create_engine(f"sqlite:///{root / 'expense_tracker.sqlite'}")
    with engine.connect() as connection:
        automated = connection.execute(
            text("SELECT run_seconds FROM batch ORDER BY batch_id DESC LIMIT 1")
        ).scalar_one()
    time_saved = ((args.manual_seconds - automated) / args.manual_seconds) * 100
    result = {
        "sample_rows": 100,
        "manual_seconds": args.manual_seconds,
        "automated_seconds": round(automated, 3),
        "time_saved_percent": round(time_saved, 2),
    }
    (root / "reports").mkdir(exist_ok=True)
    (root / "reports" / "timing.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
