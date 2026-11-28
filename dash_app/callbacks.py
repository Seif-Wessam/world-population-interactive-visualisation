from dash import Input, Output, ctx, no_update

from dash_app.data import (
    PopulationDataLoadError,
    get_population_data,
    prepare_map_data,
    get_country_history,
)

import logging

logger = logging.getLogger(__name__)

from dash_app.layout import (
    EMPTY_MESSAGE,
    empty_history_figure,
)

from dash_app.ui import (
    create_population_globe,
    create_population_history_chart,
)


def initialize_globe(n_intervals, retry_clicks):
        if not n_intervals and not retry_clicks:
            return no_update, no_update, no_update
        try:
            population_data = get_population_data()

            map_data, latest_year = prepare_map_data(
                population_data
            )
            globe = create_population_globe(
                map_data,
                latest_year,
            )
            return (
                globe,
                f"Map year · {latest_year}",
                {"display": "none"},
            )
        except PopulationDataLoadError:
            logger.exception(
                "Population data retrieval failed."
            )
            return (
                no_update,
                "Map unavailable",
                {"display": "block"},
            )

    
def register_callbacks(app):

    app.callback(
        Output("population-globe", "figure"),
        Output("map-year", "children"),
        Output("population-error", "style"),
        Input("initial-load", "n_intervals"),
        Input("retry-population", "n_clicks"),
        prevent_initial_call=True,
        running=[
            (
                Output("retry-population", "disabled"),
                True,
                False,
            ),
            (
                Output("retry-population", "children"),
                "Retrying...",
                "Retry",
            ),
            (
                Output("population-status", "children"),
                "Retrieving population data...",
                "",
            ),
        ],
    )(initialize_globe)
    @app.callback(
        Output("population-history", "figure"),
        Output("history-message", "children"),
        Output("country-name", "children"),
        Output("country-population", "children"),
        Output("country-year", "children"),
        Output("population-globe", "clickData"),
        Input("population-globe", "clickData"),
        Input("reset-history", "n_clicks"),
        prevent_initial_call=True,
    )
    def update_country_history(click_data, reset_clicks):

        if ctx.triggered_id == "reset-history":
            return (
                empty_history_figure(),
                EMPTY_MESSAGE,
                "Choose a country",
                "—",
                "Latest available population",
                None,
            )

        if not click_data or not click_data.get("points"):
            return (no_update,) * 6

        country_iso3 = click_data["points"][0].get("location")

        if not country_iso3:
            return (no_update,) * 6

        try:
            population_data = get_population_data()

        except PopulationDataLoadError:

            logger.exception(
                "Country history retrieval failed."
            )

            return (
                empty_history_figure(),
                "Population data is currently unavailable.",
                country_iso3,
                "—",
                "No available observation",
                no_update,
            )

        history = get_country_history(
            population_data,
            country_iso3,
        )

        available = history.dropna(subset=["population"])

        if available.empty:
            return (
                empty_history_figure(),
                "No population history is available for this economy.",
                country_iso3,
                "—",
                "No available observation",
                no_update,
            )

        latest = available.sort_values("date").iloc[-1]

        return (
            create_population_history_chart(history),
            "",
            latest["country"],
            f'{latest["population"]:,.0f}',
            f'Latest available population · {int(latest["date"])}',
            no_update,
        )