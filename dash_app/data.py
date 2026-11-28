import json
from functools import lru_cache
@lru_cache(maxsize=1)
def get_population_data():
    """Retrieve and cache population data on first request."""

    import boto3

    s3_client = boto3.client(
        "s3",
        region_name="eu-north-1",
    )

    raw_data = load_population_data(
        bucket_name="webgis-population-app",
        object_key="data/enriched_population_data.json",
        s3_client=s3_client,
    )

    return prepare_population_data(raw_data)


class PopulationDataLoadError(Exception):
    """Raised when population data cannot be read from S3."""


def load_population_data(bucket_name, object_key, s3_client):
    """Read population records from S3 and return a DataFrame."""
    import pandas as pd
    from botocore.exceptions import BotoCoreError, ClientError
    try:        
        response = s3_client.get_object(
            Bucket=bucket_name,
            Key=object_key,
        )
        contents = response["Body"].read()    
    except (BotoCoreError, ClientError) as error:
        raise PopulationDataLoadError(
            "Could not load population data from S3."
        ) from error

    records = json.loads(contents)
    records_dataframe = pd.DataFrame(records)
    return records_dataframe

def prepare_population_data(dataframe):
    """Return a copy with observation years converted to integers."""
    prepared = dataframe.copy()
    prepared["date"] = prepared["date"].astype(int)
    return prepared

def get_country_history(dataframe, country_iso3):
    """Return a non-aggregate economy's records, ordered by year."""
    country_history = dataframe.loc[
        (dataframe["country_iso3"] == country_iso3)
        & (dataframe["is_aggregate"] == False)
    ].copy()
    
    return country_history.sort_values("date")


def prepare_map_data(population_data):
    """Prepare the latest sufficiently complete population map."""

    economies = population_data.loc[
        (population_data["is_aggregate"] == False)
        & population_data["population"].notna()
    ].copy()

    economies["country_iso3"] = (
        economies["country_iso3"]
        .fillna("")
        .str.strip()
        .str.upper()
    )

    economies = economies.loc[
        economies["country_iso3"] != ""
    ]

    economy_counts = (
        economies.groupby("date")["country_id"].nunique()
    )

    eligible_years = economy_counts[economy_counts > 200]

    if eligible_years.empty:
        raise ValueError(
            "No year has population data for more than 200 economies."
        )

    latest_year = eligible_years.index.max()

    map_data = economies.loc[
        economies["date"] == latest_year
    ]

    return map_data, latest_year