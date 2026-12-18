import pytest
import numpy as np
import pandas as pd
import agentic_framework.cache as cache
import agentic_framework.mcp_client as mcp_client
import mcp


def test_consolidate_dfs_invalid_schema():
    equal_df1 = pd.DataFrame({"a":[1, 2, 3]})
    equal_df2 = pd.DataFrame({"a":[1, 2, 3]})
    with pytest.raises(ValueError):
        cache.consolidate_dfs(equal_df1, equal_df2)

def test_consolidate_dfs_columns_equality():
    df_null = pd.DataFrame({"year": [1, 2, 3], "value": [3, 4, 5], "indicator_id": "", "country_iso3": ""})
    df_normal = pd.DataFrame({"year": [1, 2, 3], "value": [3, 4, 5], "indicator_id": "", "country_iso3": ""})
    output, years = cache.consolidate_dfs(df_null, df_normal)
    assert output.equals(df_null)


def test_consolidate_dfs_inequality():
    #arrange
    conflict_df1 = pd.DataFrame({"year": [1, 2, 3], "value": [4, 5, 6], "indicator_id": "", "country_iso3": ""})
    conflict_df2 = pd.DataFrame({"year": [1, 2, 3], "value": [4, 7, 6], "indicator_id": "", "country_iso3": ""}) 
    #act
    output, years = cache.consolidate_dfs(conflict_df1, conflict_df2)
    output = output.reset_index(drop=True)
    #assert
    assert output.equals(pd.DataFrame({"year": [1, 2, 2, 3], "value": [4, 5, 7, 6], "indicator_id": "", "country_iso3": ""}))
    assert years == [2]


def forbidden_call(*args, **kwargs):
    pytest.fail("This function should not have been called")

@pytest.fixture
def patch_get_database_id(monkeypatch):
    monkeypatch.setattr(cache, "get_database_id", lambda json_path: "WB_ESG" )

@pytest.fixture
def patch_fetch_all_observations(monkeypatch, OBS_VALUE):
    async def fake_fetch_observations(
                    client, 
                    database_id, 
                    indicator_id,
                    country_code,
                    start_year,
                    end_year):
        data = {"data": [{"TIME_PERIOD": "2020", "OBS_VALUE": f"{OBS_VALUE}"}]}
        return  data                  
    monkeypatch.setattr(mcp_client, "fetch_all_observations", fake_fetch_observations)

class MonkeyPatchMcpConnection:
    def __init__(self,
                 url, 
                 mode
                 ):
        self.url = url
        self.mode = mode

    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc, tb):
        pass 

@pytest.fixture
def patch_mcp_connection(monkeypatch):
    monkeypatch.setattr(mcp, "Client", MonkeyPatchMcpConnection)


@pytest.mark.parametrize("OBS_VALUE, value_1, value_2, expected_output_value", 
                            [
                                (   
                                    4.7,
                                    4.5,
                                    4.7,
                                    4.7,
                                ),
                                (
                                    4.5,
                                    4.5,
                                    4.7,
                                    4.5,
                                ),
                                (
                                    4.9,
                                    4.5,
                                    4.7,
                                    4.9,
                                ),
                            ]
                        )
@pytest.mark.asyncio
async def test_correct_conflicts( 
                                OBS_VALUE, 
                                value_1,
                                value_2,
                                expected_output_value,
                                patch_get_database_id, 
                                patch_mcp_connection,  
                                patch_fetch_all_observations, 
                                json_metadata_path="",
                                 ):
    df1 = pd.DataFrame({"indicator_id": ["WB_ESG_EN_ATM_CO2E_PC"], "year": [2020], "value": [value_1], "country_iso3": ["FRA"]})
    df2 = pd.DataFrame({"indicator_id": ["WB_ESG_EN_ATM_CO2E_PC"], "year": [2020], "value": [value_2], "country_iso3": ["FRA"]})
    expected_output = pd.DataFrame({"indicator_id": ["WB_ESG_EN_ATM_CO2E_PC"], "year": [2020], "value": [expected_output_value], "country_iso3": ["FRA"]})
    output = await cache.correct_conflicts(df1, df2, json_metadata_path)
    assert output.equals(expected_output)

@pytest.mark.asyncio
async def test_correct_conflicts_identical(monkeypatch):

    df1 = pd.DataFrame({"indicator_id": ["WB_ESG_EN_ATM_CO2E_PC"], 
                        "year": [2020], 
                        "value": [4.9], 
                        "country_iso3": ["FRA"]})
    df2 = df1.copy()
    monkeypatch.setattr(cache, "get_database_id", forbidden_call)

    output = await cache.correct_conflicts(df1, df2, "")
    
    assert output.equals(df1)

