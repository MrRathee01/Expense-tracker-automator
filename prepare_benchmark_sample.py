import argparse
from pathlib import Path

import pandas as pd

from clean import parse_amount


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "data" / "messy_expenses.xlsx"
OUTPUT = ROOT / "data" / "benchmark_100.xlsx"


def select_valid_rows(source: pd.DataFrame, row_count: int = 100, seed: int = 2026) -> pd.DataFrame:
    if "amount" not in source.columns:
        raise ValueError("The source workbook must contain an amount column.")
    if row_count < 1:
        raise ValueError("The requested row count must be positive.")
    valid_indices = []
    for index, value in source["amount"].items():
        try:
            parse_amount(value)
        except ValueError:
            continue
        valid_indices.append(index)
    if len(valid_indices) < row_count:
        raise ValueError(
            f"Only {len(valid_indices)} rows have valid amounts; {row_count} are required."
        )
    return (
        source.loc[valid_indices]
        .sample(n=row_count, random_state=seed)
        .reset_index(drop=True)
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create a fixed 100-row synthetic workbook for fair manual timing."
    )
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    if OUTPUT.exists() and not args.overwrite:
        parser.error(f"{OUTPUT.name} already exists. Use --overwrite to replace it.")
    try:
        sample = select_valid_rows(pd.read_excel(SOURCE), seed=args.seed)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    sample.to_excel(OUTPUT, index=False)
    print(f"Created {len(sample)} valid synthetic rows in {OUTPUT}.")


if __name__ == "__main__":
    main()
