import pandas as pd
import pytest

from prepare_benchmark_sample import select_valid_rows


def test_select_valid_rows_returns_reproducible_sample():
    source = pd.DataFrame(
        {
            "txn_id": [f"T{index}" for index in range(10)],
            "amount": ["10", "20", "", "30", "40", "bad", "50", "60", "70", "80"],
        }
    )

    sample = select_valid_rows(source, row_count=5, seed=23)
    repeated = select_valid_rows(source, row_count=5, seed=23)

    assert len(sample) == 5
    assert sample.equals(repeated)
    assert sample["amount"].ne("").all()
    assert sample["amount"].ne("bad").all()


def test_sample_creation_requires_enough_valid_amounts():
    with pytest.raises(ValueError, match="Only 1 rows"):
        select_valid_rows(pd.DataFrame({"amount": ["10", "bad"]}), row_count=2)
