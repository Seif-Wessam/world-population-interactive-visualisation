import pandas as pd
import boto3
import io
import mcp
import json

def consolidate_dfs(df1, df2):
    expected_columns = {"indicator_id", "country_iso3", "year", "value"}
    if expected_columns.difference(df1.columns) != set() or set(expected_columns).difference(df2.columns) != set():
        raise ValueError(f"Required columns are:{expected_columns}")
    if df1.equals(df2):
        return df1, []
    dfs = pd.concat([df1, df2], ignore_index=True)
    dfs = dfs.sort_values(by="year")
    dfs = dfs.drop_duplicates()
    count_years = dfs.value_counts("year")
    conflict_years = count_years[count_years>1].reset_index()['year']
    return dfs, conflict_years.to_list()


def get_database_id(s3_metadata_file_location):
    s3 = boto3.client('s3', region_name="eu-north-1")
    bucket_name = "webgis-population-app"
    metadata_s3_contents = s3.get_object(Bucket=bucket_name, Key=s3_metadata_file_location)
    metadata_file_contents = (io.BytesIO(metadata_s3_contents['Body'].read()))
    module = json.load(metadata_file_contents)
    database_id = module['indicator_metadata']['database_id']
    return database_id


async def correct_conflicts(df1, df2, json_metadata_path):
    output, years = consolidate_dfs(df1, df2)
    if years == []:
        return output
    #call the mcp server on the current data to resolve the conflict
    database_id = get_database_id(json_metadata_path) 
    mcp_url = "https://maimcpext.worldbank.org/ext/data360/mcp"
    async with mcp.Client(mcp_url, mode="legacy") as client:
        from agentic_framework.mcp_client import fetch_all_observations
        import numpy as np
        records = await fetch_all_observations(
                                client=client, 
                                database_id=database_id,
                                indicator_id=output['indicator_id'].unique()[0],
                                country_code=output['country_iso3'].unique()[0],
                                start_year=int(np.min(years)),
                                end_year=int(np.max(years)))
        for year_value_dict in records['data']:
            output.loc[output['year'] == int(year_value_dict['TIME_PERIOD']), ['value']]  = float(year_value_dict['OBS_VALUE'])
    output = output.drop_duplicates()
    return output


