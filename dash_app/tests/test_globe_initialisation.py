from dash_app.ui import create_empty_globe


def test_empty_globe_requires_no_population_data():
    figure = create_empty_globe()

    assert figure["data"][0]["lat"] == []
    assert figure["data"][0]["lon"] == []


def test_empty_globe_uses_orthographic_projection():
    figure = create_empty_globe()

    projection = figure["layout"]["geo"]["projection"]

    assert projection["type"] == "orthographic"


def test_empty_globe_preserves_uirevision():
    figure = create_empty_globe()

    assert (
        figure["layout"]["uirevision"]
        == "population-globe"
    )