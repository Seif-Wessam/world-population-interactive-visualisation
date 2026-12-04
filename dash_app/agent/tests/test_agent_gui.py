"""Offline tests for the Dash agent page and its synchronous MVP callback.

Run from the repository root:
    python -m pytest dash_app/agent/tests/test_agent_gui.py -v

Assumes dash_app/agent/layout.py and dash_app/agent/callbacks.py are in place.
"""

import logging
from dash import html

import pandas as pd
import pytest
from dash import dash_table

from dash_app.agent import agent_callbacks 
from dash_app.agent.agent_layout import create_agent_layout


class FakeApp:
    """Capture callbacks without creating a Dash server or loading S3."""

    logger = logging.getLogger("test_agent_gui")

    def __init__(self):
        self.outputs = None
        self.javascript = None

    def clientside_callback(self, javascript, *args, **kwargs):
        # The initial Output declarations precede Input/State declarations.
        self.outputs = [item for item in args if type(item).__name__ == "Output"]
        self.javascript = javascript


@pytest.fixture
def callback():
    app = FakeApp()
    agent_callbacks.register_agent_callbacks(app)
    assert app.javascript is not None
    return app


@pytest.fixture
def outcome():
    return {
        "results": pd.DataFrame(
            {"year": [2022, 2023], "population": [112618250.0, 114535772.0],
             "life_expectancy": [71.010, 71.633]}
        ),
        "sql": "SELECT year, population, life_expectancy FROM observations",
        "selections": [
            {"database_id": "WB_WDI", "indicator_id": "WB_WDI_SP_POP_TOTL",
             "metric": "Population, total", "country_code": "EGY",
             "start_year": 2000, "end_year": 2023},
            {"database_id": "WB_WDI", "indicator_id": "WB_WDI_SP_DYN_LE00_IN",
             "metric": "Life expectancy", "country_code": "EGY",
             "start_year": 2000, "end_year": 2023},
        ],
        "answer": "Egypt's population increased over the observed period.",
        "analysis_status": "complete",
        "analysis_reason": None,
    }


def walk(component):
    """Traverse Dash components without rendering a browser page."""
    if isinstance(component, (tuple, list)):
        for child in component:
            yield from walk(child)
    elif hasattr(component, "to_plotly_json"):
        yield component
        yield from walk(getattr(component, "children", None))


def test_layout_has_all_expected_ids(callback):
    component_ids = {getattr(x, "id", None) for x in walk(create_agent_layout())}
    required = {
        "agent-question", "agent-submit", "agent-summary",
        "agent-results", "agent-sql", "agent-metadata",
        "agent-progress-text",
        "agent-progress-bar",
        "agent-progress-next",
        "agent-progress-container",
    }
    assert required <= component_ids
    callback_ids = {out.component_id for out in callback.outputs}
    assert callback_ids <= component_ids


def test_render_result_contains_correct_table_and_metadata(outcome):
    summary, table, sql, metadata = agent_callbacks.render_result(outcome)
    assert "2 indicator(s)" in summary.children
    assert "2 result row(s)" in summary.children
    assert isinstance(table, dash_table.DataTable)
    assert [c["id"] for c in table.columns] == [
        "year", "population", "life_expectancy"
    ]
    assert table.data[1]["population"] == 114535772.0
    assert sql == outcome["sql"]
    assert len(metadata.children) == 2


def test_render_result_handles_missing_values(outcome):
    outcome["results"].loc[0, "life_expectancy"] = float("nan")
    _, table, _, _ = agent_callbacks.render_result(outcome)
    assert table.data[0]["life_expectancy"] is None


def test_render_result_rejects_non_dataframe(outcome):
    outcome["results"] = [{"year": 2023}]
    with pytest.raises(TypeError, match="DataFrame"):
        agent_callbacks.render_result(outcome)


def test_clientside_callback_is_registered(callback):
    assert isinstance(callback.javascript, str)
    assert len(callback.outputs) == 3
    assert {
        output.component_id
        for output in callback.outputs
    } == {
        "agent-results",
        "agent-sql",
        "agent-metadata",
    }


def test_live_mode_is_opt_in(monkeypatch):
    from dash_app import app as dashboard
    monkeypatch.setattr(dashboard, "ENABLE_AI_ANALYST", True)
    monkeypatch.delenv("AGENT_UI_LIVE", raising=False)
    client = dashboard.server.test_client()

    response = client.post(
        "/test-agent-stream",
        json={
            "question": "Population of Egypt?"
        },
    )

    assert response.status_code == 403
    assert "disabled" in response.get_json()["error"].lower()


@pytest.mark.parametrize(
    "status,label",
    [
        ("complete", "Answer generated."),
        (
            "partial",
            "Analysis incomplete — available results are shown below.",
        ),
    ],
)
def test_answer_and_available_results_are_displayed(
    outcome, status, label
):

    outcome["analysis_status"] = status
    if status == "partial":
        outcome["analysis_reason"] = "turn_limit_reached"
        outcome["answer"] = (
            "A query result is available, but the analysis "
            "could not be completed."
        )

    values = agent_callbacks.render_analysis(outcome)
    assert len(values) == 3

    components = list(walk(values[0]))
    by_id = {
        getattr(component, "id", None): component
        for component in components
        if getattr(component, "id", None)
    }

    assert by_id["agent-analysis-status"].children == label
    assert by_id["agent-answer"].children == outcome["answer"]

    table = by_id["agent-result-table"]
    assert isinstance(table, dash_table.DataTable)
    assert len(table.data) == len(outcome["results"])
    assert table.data[1]["population"] == 114535772.0
    assert values[1] == outcome["sql"]

    assert components.index(
        by_id["agent-answer"]
    ) < components.index(table)


def test_failed_outcome_without_dataframe(
    callback, monkeypatch, outcome
):
    monkeypatch.setenv("AGENT_UI_LIVE", "1")
    monkeypatch.setenv("AGENT_SKIP_S3", "1")

    outcome.update(
        results=None,
        sql=None,
        answer="No SQL query completed successfully.",
        analysis_status="failed",
        analysis_reason="sql_attempt_limit_reached",
    )
    monkeypatch.setattr(
        agent_callbacks, "run_agent", lambda question: outcome
    )

    values = agent_callbacks.render_analysis(outcome)
    components = list(walk(values[0]))

    assert len(values) == len(callback.outputs)
    assert values[1] == ""
    assert not any(
        isinstance(component, dash_table.DataTable)
        for component in components
    )

    answer = next(
        component
        for component in components
        if getattr(component, "id", None) == "agent-answer"
    )
    assert answer.children == outcome["answer"]




from collections import Counter


def test_agent_layout_ids_are_unique():
    ids = [
        component.id
        for component in walk(create_agent_layout())
        if getattr(component, "id", None) is not None
    ]
    duplicates = {
        component_id: count
        for component_id, count in Counter(ids).items()
        if count > 1
    }

    assert not duplicates, f"Duplicate component IDs: {duplicates}"