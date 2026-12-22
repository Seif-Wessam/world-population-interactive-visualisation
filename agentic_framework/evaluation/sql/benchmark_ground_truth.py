"""Independent pandas reference calculations for the SQL-only benchmark.

The selected datasets are manually specified. No LLM or generated SQL is used.
"""

import pandas as pd


def calculate_expected(case, observations):
    """Calculate a canonical result from validated, normalized MCP rows."""
    operation = case["operation"]
    selections = case["selections"]
    keys = ["indicator_id", "country_iso3", "year"]
    if observations.duplicated(keys).any():
        raise ValueError("Duplicate observations in reference data.")

    # Preserve the association between every measurement, country and year.
    # Reject incomplete regular fixtures; permit missing data only explicitly.
    series = []
    missing_any = False
    for selection in selections:
        rows = observations.loc[
            observations["indicator_id"].eq(selection["indicator_id"])
            & observations["country_iso3"].eq(selection["country_code"])
            & observations["year"].between(
                selection["start_year"], selection["end_year"]
            )
        ]
        years = range(selection["start_year"], selection["end_year"] + 1)
        values = rows.set_index("year")["value"].reindex(years)
        values.index.name = "year"
        missing = values.isna().any()
        missing_any = missing_any or missing
        if missing and not case.get("allow_missing", False):
            raise ValueError(
                f"{case['id']}: incomplete source data for "
                f"{selection['indicator_id']} / {selection['country_code']}"
            )
        if values.notna().sum() == 0:
            raise ValueError(f"{case['id']}: no usable observations")
        series.append(values)

    if case.get("require_missing", False) and not missing_any:
        raise ValueError(f"{case['id']}: missing-data fixture has no missing values")

    if case.get("require_missing_endpoint", False):
        first = series[0]
        if pd.notna(first.iloc[0]) and pd.notna(first.iloc[-1]):
            raise ValueError(f"{case['id']}: neither endpoint is missing")

    def scalar(name, value):
        # Explicit float for missing numeric values; Parquet preserves this type.
        return pd.DataFrame({name: [float('nan') if pd.isna(value) else value]})

    def endpoints(values):
        return values.iloc[0], values.iloc[-1]

    def percentage(start, end):
        if pd.isna(start) or pd.isna(end) or start == 0:
            return float('nan')
        return 100.0 * (end - start) / start

    def table(values):
        return values.rename("value").reset_index()

    values = series[0]
    if operation == "value":
        if len(series) != 1 or len(values) != 1:
            raise ValueError("Scalar retrieval requires one dataset/year.")
        return scalar("value", values.iloc[0])
    if operation == "series":
        return table(values)
    if operation == "selected_years":
        return table(values.loc[case["years"]])
    if operation in {"mean", "min", "max"}:
        return scalar(operation, getattr(values, operation)())
    if operation in {"change", "absolute_change", "percentage_change"}:
        start, end = endpoints(values)
        if operation == "absolute_change":
            return scalar("absolute_change", end - start)
        if operation == "percentage_change":
            return scalar("percentage_change", percentage(start, end))
        return pd.DataFrame({
            "absolute_change": [end - start],
            "percentage_change": [percentage(start, end)],
        })
    if operation == "range":
        low, high = values.min(), values.max()
        return pd.DataFrame({"min": [low], "max": [high], "range": [high - low]})
    if operation == "extreme_year":
        # Series is ordered by year; idxmax/idxmin return the first tied year.
        year = values.idxmax() if case["extreme"] == "max" else values.idxmin()
        return pd.DataFrame({"year": [year], "value": [values.loc[year]]})
    if operation == "threshold_count":
        return scalar("count", int(values.gt(case["threshold"]).sum()))
    if operation == "missing_count":
        return scalar("missing_count", int(values.isna().sum()))
    if operation == "country_change":
        records = []
        for selection, data in zip(selections, series):
            start, end = endpoints(data)
            records.append({
                "country_iso3": selection["country_code"],
                "start_value": start,
                "end_value": end,
                "percentage_change": percentage(start, end),
            })
        return pd.DataFrame(records)
    if operation in {"country_difference", "indicator_difference"}:
        if len(series) != 2 or any(len(data) != 1 for data in series):
            raise ValueError("Difference requires two single-year datasets.")
        return scalar("difference", series[0].iloc[0] - series[1].iloc[0])
    if operation in {"ratio", "ratio_series"}:
        if len(series) != 2 or not series[0].index.equals(series[1].index):
            raise ValueError("Ratio requires two aligned annual datasets.")
        denominator = series[1].where(series[1].ne(0))
        result = series[0] / denominator
        return scalar("value", result.iloc[0]) if operation == "ratio" else table(result)
    if operation == "indicator_percentage_changes":
        return pd.DataFrame([
            {"indicator_id": selection["indicator_id"],
             "percentage_change": percentage(*endpoints(data))}
            for selection, data in zip(selections, series)
        ])
    if operation in {"country_values", "country_series", "indicator_values",
                     "indicator_series", "country_indicator_values"}:
        records = []
        for selection, data in zip(selections, series):
            for year, value in data.items():
                record = {}
                if operation.startswith("country"):
                    record["country_iso3"] = selection["country_code"]
                if operation.startswith("indicator") or operation == "country_indicator_values":
                    record["indicator_id"] = selection["indicator_id"]
                if operation.endswith("_series"):
                    record["year"] = year
                record["value"] = value
                records.append(record)
        result = pd.DataFrame(records)
        if case.get("ranking") == "desc":
            result = result.sort_values(["value", "country_iso3"], ascending=[False, True])
        return result.reset_index(drop=True)
    raise ValueError(f"Unsupported operation: {operation}")
