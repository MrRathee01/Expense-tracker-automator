def validate_chart_configuration(
    config: dict,
    field_types: dict[str, str],
    available_fields: set[str],
) -> str | None:
    chart_type = config.get("chart_type")
    if chart_type not in {"Bar", "Line", "Scatter"}:
        return "Choose a bar, line, or scatter chart."

    x_field = config.get("x")
    if x_field not in field_types or x_field not in available_fields:
        return "The selected horizontal field is not available in this upload."

    if chart_type == "Scatter" and field_types[x_field] not in {"numeric", "date"}:
        return "A scatter plot needs a numeric or date horizontal field."

    series_field = config.get("series")
    if series_field is not None and (
        series_field not in field_types or series_field not in available_fields
    ):
        return "The selected grouping field is not available in this upload."

    if chart_type == "Scatter":
        value_field = config.get("value")
        if (
            value_field not in field_types
            or value_field not in available_fields
            or field_types[value_field] != "numeric"
        ):
            return "A scatter plot needs an available numeric vertical field."
    else:
        aggregation = config.get("aggregation")
        if aggregation not in {"Sum", "Average", "Count"}:
            return "Choose sum, average, or count as the chart aggregation."
        if aggregation != "Count":
            value_field = config.get("value")
            if (
                value_field not in field_types
                or value_field not in available_fields
                or field_types[value_field] != "numeric"
            ):
                return "Sum and average need an available numeric value field."
    return None
