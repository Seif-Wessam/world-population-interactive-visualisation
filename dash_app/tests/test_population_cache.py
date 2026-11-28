from unittest.mock import patch
import pandas as pd
from dash_app.data import get_population_data


def test_population_data_is_cached():

    get_population_data.cache_clear()

    mock_data = pd.DataFrame({
        "date": ["2025"],
        "country_iso3": ["CHE"],
        "population": [9000000],
    })

    try:
        with patch("boto3.client") as mock_client:

            with patch(
                "dash_app.data.load_population_data",
                return_value=mock_data,
            ) as mock_loader:

                first = get_population_data()
                second = get_population_data()

                assert first is second

                assert mock_loader.call_count == 1
                assert mock_client.call_count == 1

                cache_info = (
                    get_population_data.cache_info()
                )

                assert cache_info.hits == 1
                assert cache_info.misses == 1

    finally:
        get_population_data.cache_clear()