from chart_config import validate_chart_configuration


FIELD_TYPES = {
    "department": "text",
    "amount": "numeric",
    "txn_date": "date",
}


def test_valid_bar_chart_configuration_is_accepted():
    config = {
        "chart_type": "Bar",
        "x": "department",
        "value": "amount",
        "aggregation": "Sum",
        "series": None,
    }

    assert validate_chart_configuration(config, FIELD_TYPES, set(FIELD_TYPES)) is None


def test_scatter_chart_rejects_text_horizontal_axis():
    config = {
        "chart_type": "Scatter",
        "x": "department",
        "value": "amount",
    }

    assert validate_chart_configuration(config, FIELD_TYPES, set(FIELD_TYPES)) == (
        "A scatter plot needs a numeric or date horizontal field."
    )


def test_aggregation_rejects_missing_or_non_numeric_value_field():
    config = {
        "chart_type": "Line",
        "x": "txn_date",
        "value": "department",
        "aggregation": "Average",
    }

    assert validate_chart_configuration(config, FIELD_TYPES, set(FIELD_TYPES)) == (
        "Sum and average need an available numeric value field."
    )


def test_chart_configuration_rejects_fields_not_in_this_upload():
    config = {
        "chart_type": "Bar",
        "x": "vendor",
        "value": "amount",
        "aggregation": "Sum",
    }

    assert validate_chart_configuration(config, FIELD_TYPES, set(FIELD_TYPES)) == (
        "The selected horizontal field is not available in this upload."
    )
