from unittest.mock import patch

from dash import no_update

from dash_app.callbacks import initialize_globe
from dash_app.data import PopulationDataLoadError


def test_no_initialization_trigger():

    with patch(
        "dash_app.callbacks.get_population_data"
    ) as loader:

        result = initialize_globe(0, 0)

        assert result == (
            no_update,
            no_update,
            no_update,
        )

        loader.assert_not_called()


def test_successful_globe_initialization():

    population_data = object()
    map_data = object()
    globe = {"data": [], "layout": {}}

    with (
        patch(
            "dash_app.callbacks.get_population_data",
            return_value=population_data,
        ) as loader,
        patch(
            "dash_app.callbacks.prepare_map_data",
            return_value=(map_data, 2025),
        ) as prepare,
        patch(
            "dash_app.callbacks.create_population_globe",
            return_value=globe,
        ) as create,
    ):

        result = initialize_globe(1, 0)

        assert result == (
            globe,
            "Map year · 2025",
            {"display": "none"},
        )

        loader.assert_called_once()
        prepare.assert_called_once_with(population_data)
        create.assert_called_once_with(map_data, 2025)


def test_population_retrieval_failure():

    with (
        patch(
            "dash_app.callbacks.get_population_data",
            side_effect=PopulationDataLoadError(
                "Simulated S3 failure"
            ),
        ),
        patch(
            "dash_app.callbacks.prepare_map_data"
        ) as prepare,
        patch(
            "dash_app.callbacks.create_population_globe"
        ) as create,
    ):

        result = initialize_globe(1, 0)

        assert result == (
            no_update,
            "Map unavailable",
            {"display": "block"},
        )

        prepare.assert_not_called()
        create.assert_not_called()


def test_successful_retry_after_failure():

    population_data = object()
    map_data = object()
    globe = {"data": [], "layout": {}}

    with (
        patch(
            "dash_app.callbacks.get_population_data",
            side_effect=[
                PopulationDataLoadError("S3 unavailable"),
                population_data,
            ],
        ) as loader,
        patch(
            "dash_app.callbacks.prepare_map_data",
            return_value=(map_data, 2025),
        ),
        patch(
            "dash_app.callbacks.create_population_globe",
            return_value=globe,
        ),
    ):

        first_result = initialize_globe(1, 0)

        assert first_result[2] == {
            "display": "block"
        }

        retry_result = initialize_globe(1, 1)

        assert retry_result == (
            globe,
            "Map year · 2025",
            {"display": "none"},
        )

        assert loader.call_count == 2


def test_failed_retry_preserves_error():

    with patch(
        "dash_app.callbacks.get_population_data",
        side_effect=PopulationDataLoadError(
            "S3 unavailable"
        ),
    ) as loader:

        first_result = initialize_globe(1, 0)
        retry_result = initialize_globe(1, 1)

        assert first_result == retry_result

        assert retry_result == (
            no_update,
            "Map unavailable",
            {"display": "block"},
        )

        assert loader.call_count == 2


from dash import Dash

from dash_app.callbacks import register_callbacks


def test_callback_registration_does_not_load_data():

    app = Dash(__name__)

    with patch(
        "dash_app.callbacks.get_population_data"
    ) as loader:

        register_callbacks(app)

        loader.assert_not_called()


