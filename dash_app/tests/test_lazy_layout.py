from dash_app.layout import create_layout


def find_component(component, component_id):
    if getattr(component, "id", None) == component_id:
        return component

    children = getattr(component, "children", None)

    if children is None:
        return None

    if not isinstance(children, (list, tuple)):
        children = [children]

    for child in children:
        result = find_component(child, component_id)

        if result is not None:
            return result

    return None


def test_layout_without_population_data():
    layout = create_layout()

    assert layout is not None


def test_initial_map_year():
    layout = create_layout()
    badge = find_component(layout, "map-year")

    assert badge is not None
    assert badge.children == "Loading map year..."


def test_initial_load_triggers_once():
    layout = create_layout()
    trigger = find_component(layout, "initial-load")

    assert trigger is not None
    assert trigger.n_intervals == 0
    assert trigger.max_intervals == 1


def test_initial_globe_is_empty():
    layout = create_layout()
    globe = find_component(layout, "population-globe")

    assert globe is not None
    assert globe.figure["data"][0]["lat"] == []
    assert globe.figure["data"][0]["lon"] == []


def test_population_error_initially_hidden():

    layout = create_layout()

    error = find_component(
        layout,
        "population-error",
    )

    assert error is not None
    assert error.style == {"display": "none"}


def test_retry_button_exists():

    layout = create_layout()

    button = find_component(
        layout,
        "retry-population",
    )

    assert button is not None
    assert button.n_clicks == 0
    assert button.children == "Retry"


def test_population_status_exists():

    layout = create_layout()

    status = find_component(
        layout,
        "population-status",
    )

    assert status is not None
    assert status.role == "status"


def test_globe_loading_component_exists():

    layout = create_layout()

    loading = find_component(
        layout,
        "globe-loading",
    )

    assert loading is not None
    assert loading.type == "circle"

    globe = find_component(
        loading,
        "population-globe",
    )

    assert globe is not None


