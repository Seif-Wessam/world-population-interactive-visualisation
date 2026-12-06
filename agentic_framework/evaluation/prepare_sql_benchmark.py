import asyncio
import json
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd

from mcp import Client

from agentic_framework.main import (
    retrieve_dataset,
    verify_observation_scope,
)

from agentic_framework.mcp_client import MCP_URL

from agentic_framework.transform import (
    normalize_observations,
    normalize_metadata,
)

from agentic_framework.analytics import (
    create_connection,
    get_schema,
)


BASE_DIR = Path(__file__).parent

CASES_PATH = BASE_DIR / "sql_benchmark_cases.json"

FIXTURES_DIR = BASE_DIR / "fixtures"

APPROVED_TABLES = {"observations", "indicators"}


# prepare the deterministic results of the SQL benchmark cases for testing
def calculate_expected(case, observations):

    operation = case["operation"]

    if operation == "value":

        assert len(observations) == 1

        value = observations.iloc[0]["value"]

        if pd.isna(value):
            raise ValueError("Missing reference value.")

        return pd.DataFrame({
            "value": [value]
        })

    if operation == "series":

        return (
            observations[["year", "value"]]
            .sort_values("year")
            .reset_index(drop=True)
        )

    if operation == "mean":

        return pd.DataFrame({
            "mean": [observations["value"].mean()]
        })

    if operation == "change":

        selection = case["selections"][0]

        values = observations.set_index("year")["value"]

        start = values.loc[selection["start_year"]]
        end = values.loc[selection["end_year"]]

        if pd.isna(start) or pd.isna(end):
            raise ValueError("Missing endpoint value.")

        return pd.DataFrame({
            "absolute_change": [end - start],
            "percentage_change": [
                100 * (end - start) / start
                if start != 0 else None
            ],
        })

    if operation == "country_change":

        records = []

        for selection in case["selections"]:

            country = selection["country_code"]

            values = (
                observations.loc[
                    observations["country_iso3"] == country
                ]
                .set_index("year")["value"]
            )

            start = values.loc[selection["start_year"]]
            end = values.loc[selection["end_year"]]

            if pd.isna(start) or pd.isna(end):
                raise ValueError("Missing endpoint value.")

            records.append({
                "country_iso3": country,
                "start_value": start,
                "end_value": end,
                "percentage_change": (
                    100 * (end - start) / start
                    if start != 0 else None
                ),
            })

        return pd.DataFrame(records)

    raise ValueError(
        f"Unsupported operation: {operation}"
    )


#MCP preparation and fixture preparation
async def prepare_benchmark():

    cases = json.loads(
        CASES_PATH.read_text(encoding="utf-8")
    )

    FIXTURES_DIR.mkdir(exist_ok=True)

    async with Client(MCP_URL, mode="legacy") as client:

        for case in cases:

            print(f"\nPreparing {case['id']}")

            observations_list = []
            indicators_list = []

            case_dir = FIXTURES_DIR / case["id"]
            case_dir.mkdir(exist_ok=True)

            for index, selection in enumerate(
                case["selections"]
            ):

                raw_obs, raw_meta = await retrieve_dataset(
                    client,
                    selection,
                )

                (case_dir / f"raw_{index}.json").write_text(
                    json.dumps(raw_obs, indent=2, default=str),
                    encoding="utf-8",
                )

                (case_dir / f"metadata_{index}.json").write_text(
                    json.dumps(raw_meta, indent=2, default=str),
                    encoding="utf-8",
                )

                observations = normalize_observations(
                    raw_obs,
                    selection["indicator_id"],
                )

                indicators = normalize_metadata(raw_meta)

                verify_observation_scope(
                    observations,
                    selection,
                )

                observations_list.append(observations)
                indicators_list.append(indicators)

            observations = pd.concat(
                observations_list,
                ignore_index=True,
            )

            indicators = (
                pd.concat(indicators_list, ignore_index=True)
                .drop_duplicates(
                    subset=["database_id", "indicator_id"]
                )
                .reset_index(drop=True)
            )

            if indicators["indicator_id"].duplicated().any():
                raise ValueError("Indicator ID collision.")

            if observations.duplicated(
                ["indicator_id", "country_iso3", "year"]
            ).any():
                raise ValueError("Duplicate observations.")

            expected = calculate_expected(
                case,
                observations,
            )

            con = create_connection({
                "observations": observations,
                "indicators": indicators,
            })

            try:
                schema = get_schema(con, APPROVED_TABLES)
            finally:
                con.close()

            observations.to_parquet(
                case_dir / "observations.parquet",
                index=False,
            )

            indicators.to_parquet(
                case_dir / "indicators.parquet",
                index=False,
            )

            expected.to_parquet(
                case_dir / "expected.parquet",
                index=False,
            )

            context = {
                **case,
                "schema": schema,
                "retrieved_at": datetime.now(
                    timezone.utc
                ).isoformat(),
            }

            (case_dir / "context.json").write_text(
                json.dumps(context, indent=2),
                encoding="utf-8",
            )

            print("Expected result:")
            print(expected.to_string(index=False))


if __name__ == "__main__":
    asyncio.run(prepare_benchmark())