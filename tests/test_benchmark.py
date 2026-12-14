import pytest

from benchmark import calculate_benchmark


def test_benchmark_counts_pipeline_and_human_review_time():
    result = calculate_benchmark(
        batch_id=7,
        file_name="same-100-rows.xlsx",
        manual_rows=100,
        manual_seconds=600,
        automated_rows=100,
        pipeline_seconds=120,
        review_seconds=60,
    )

    assert result["automated_total_seconds"] == 180
    assert result["time_saved_percent"] == 70


def test_benchmark_refuses_mismatched_row_counts():
    with pytest.raises(ValueError, match="different row counts"):
        calculate_benchmark(
            batch_id=7,
            file_name="other.xlsx",
            manual_rows=100,
            manual_seconds=600,
            automated_rows=99,
            pipeline_seconds=120,
            review_seconds=60,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("manual_seconds", 0),
        ("pipeline_seconds", -1),
        ("review_seconds", float("inf")),
    ],
)
def test_benchmark_rejects_invalid_timing_values(field, value):
    values = {
        "batch_id": 7,
        "file_name": "same-100-rows.xlsx",
        "manual_rows": 100,
        "manual_seconds": 600,
        "automated_rows": 100,
        "pipeline_seconds": 120,
        "review_seconds": 60,
    }
    values[field] = value

    with pytest.raises(ValueError):
        calculate_benchmark(**values)
