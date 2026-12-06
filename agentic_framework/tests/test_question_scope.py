import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, MagicMock
import pandas as pd

import pytest

from agentic_framework import llm_client
from agentic_framework import main as pipeline
from agentic_framework.llm_client import QuestionScopeError


def measurement():
    return {
        "metric": "GDP in current US dollars",
        "country_code": "CHE",
        "start_year": 2023,
        "end_year": 2023,
    }


def mock_model_response(monkeypatch, content):
    """Replace the external model call with a controlled response."""
    completion = Mock(
        return_value=SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=content)
                )
            ]
        )
    )

    monkeypatch.setattr(
        llm_client,
        "create_completion",
        completion,
    )

    return completion


@pytest.mark.parametrize(
    "status",
    ["supported", "partially_supported"],
)
def test_supported_decisions_preserve_requirements(monkeypatch, status):
    expected = {
        "status": status,
        "requirements": [measurement()],
        "relevant_question_part": (
            "What was Switzerland's GDP in current US dollars in 2023?"
            if status == "partially_supported"
            else None
        ),
    }

    completion = mock_model_response(
        monkeypatch,
        json.dumps(expected),
    )

    result = llm_client.decompose_question("Example question")

    assert result == expected
    completion.assert_called_once()


@pytest.mark.parametrize(
    "status",
    ["out_of_scope", "needs_clarification"],
)
def test_stopping_decisions_are_valid_outputs(monkeypatch, status):
    expected = {
        "status": status,
        "requirements": [],
        "relevant_question_part": None,
    }

    mock_model_response(monkeypatch, json.dumps(expected))

    result = llm_client.decompose_question("Example question")

    assert result == expected


@pytest.mark.parametrize(
    "payload",
    [
        # Old response format: a list instead of a decision object.
        [],

        # Missing status.
        {"requirements": []},

        # Unknown status.
        {"status": "approved", "requirements": []},

        # Wrong status type.
        {"status": [], "requirements": []},

        # Wrong requirements type.
        {"status": "supported", "requirements": "GDP"},

        # Supported decisions require measurements.
        {"status": "supported", "requirements": []},
        {"status": "partially_supported", "requirements": []},

        # Stopping decisions must not contain measurements.
        {
            "status": "out_of_scope",
            "requirements": [measurement()],
        },
        {
            "status": "needs_clarification",
            "requirements": [measurement()],
        },

        # Supported measurements still require valid fields.
        {
            "status": "supported",
            "requirements": [
                {**measurement(), "country_code": "Switzerland"}
            ],
        },
        {
            "status": "supported",
            "requirements": [
                {**measurement(), "start_year": 2024}
            ],
        },
    ],
)
def test_invalid_decisions_fail_validation(monkeypatch, payload):
    mock_model_response(monkeypatch, json.dumps(payload))

    with pytest.raises(ValueError):
        llm_client.decompose_question("Example question")


def test_non_json_response_fails_validation(monkeypatch):
    mock_model_response(
        monkeypatch,
        "Here is a sponge cake recipe...",
    )

    with pytest.raises(ValueError):
        llm_client.decompose_question("Example question")


@pytest.mark.parametrize(
    "status",
    ["out_of_scope", "needs_clarification"],
)
def test_stopping_decisions_never_reach_mcp(monkeypatch, status):
    # Prevent S3 initialization in this isolated pipeline test.
    monkeypatch.setenv("AGENT_SKIP_S3", "1")

    decompose = Mock(
        return_value={
            "status": status,
            "requirements": [],
        }
    )
    client = Mock()
    discover = AsyncMock()
    generate_sql = Mock()

    # Patch where main.py uses these names.
    monkeypatch.setattr(pipeline, "decompose_question", decompose)
    monkeypatch.setattr(pipeline, "Client", client)
    monkeypatch.setattr(pipeline, "discover_indicators", discover)
    monkeypatch.setattr(pipeline, "generate_routed_sql", generate_sql)

    with pytest.raises(QuestionScopeError) as caught:
        asyncio.run(
            pipeline._answer_question("Example question")
        )

    assert caught.value.status == status
    assert str(caught.value) == QuestionScopeError.MESSAGES[status]

    decompose.assert_called_once_with("Example question")
    client.assert_not_called()
    discover.assert_not_called()
    generate_sql.assert_not_called()


@pytest.mark.parametrize(
    "value",
    [None, "", "   ", 123, [], {}],
)
def test_partial_requires_nonempty_relevant_question(
    monkeypatch, value
):
    payload = {
        "status": "partially_supported",
        "requirements": [measurement()],
        "relevant_question_part": value,
    }

    mock_model_response(monkeypatch, json.dumps(payload))

    with pytest.raises(ValueError):
        llm_client.decompose_question("Example question")


def test_partial_requires_relevant_question_key(monkeypatch):
    payload = {
        "status": "partially_supported",
        "requirements": [measurement()],
    }

    mock_model_response(monkeypatch, json.dumps(payload))

    with pytest.raises(ValueError):
        llm_client.decompose_question("Example question")


def test_partial_trims_relevant_question(monkeypatch):
    payload = {
        "status": "partially_supported",
        "requirements": [measurement()],
        "relevant_question_part": (
            "  What was Switzerland's GDP in 2023?  "
        ),
    }

    mock_model_response(monkeypatch, json.dumps(payload))

    result = llm_client.decompose_question("Example question")

    assert result["relevant_question_part"] == (
        "What was Switzerland's GDP in 2023?"
    )


@pytest.mark.parametrize(
    "status",
    ["supported", "partially_supported"],
)
def test_pipeline_routes_only_the_selected_question(monkeypatch, status):
    relevant = "What was Switzerland's GDP in 2023?"

    original = (
        relevant + " Also write a Python timestamp program."
        if status == "partially_supported"
        else relevant
    )

    requirements = [measurement()]

    decision = {
        "status": status,
        "requirements": requirements,
        "relevant_question_part": (
            relevant if status == "partially_supported" else None
        ),
    }

    selection = {
        **measurement(),
        "database_id": "WB_WDI",
        "indicator_id": "test_gdp",
    }

    observations = pd.DataFrame([{
        "indicator_id": "test_gdp",
        "country_iso3": "CHE",
        "year": 2023,
        "value": 100,
    }])

    indicators = pd.DataFrame([{
        "database_id": "WB_WDI",
        "indicator_id": "test_gdp",
        "name": "GDP",
        "unit": "Current US dollars",
        "definition": "Test indicator",
    }])

    monkeypatch.setenv("AGENT_SKIP_S3", "1")

    decompose = Mock(return_value=decision)
    monkeypatch.setattr(pipeline, "decompose_question", decompose)

    # Fake the async MCP connection.
    client = object()
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=client)
    context.__aexit__ = AsyncMock(return_value=False)

    monkeypatch.setattr(
        pipeline,
        "Client",
        Mock(return_value=context),
    )

    discover = AsyncMock(return_value=[selection])
    monkeypatch.setattr(pipeline, "discover_indicators", discover)

    monkeypatch.setattr(
        pipeline,
        "retrieve_dataset",
        AsyncMock(return_value=({}, {})),
    )
    monkeypatch.setattr(
        pipeline,
        "normalize_observations",
        Mock(return_value=observations),
    )
    monkeypatch.setattr(
        pipeline,
        "normalize_metadata",
        Mock(return_value=indicators),
    )

    connection = Mock()
    monkeypatch.setattr(
        pipeline,
        "create_connection",
        Mock(return_value=connection),
    )
    monkeypatch.setattr(
        pipeline,
        "get_schema",
        Mock(return_value="test schema"),
    )

    generate_sql = Mock(return_value="SELECT value FROM observations")
    monkeypatch.setattr(pipeline, "generate_routed_sql", generate_sql)

    analyse = Mock(return_value={
        "answer": "Test answer",
        "analysis_status": "complete",
        "results": observations,
        "sql": "SELECT value FROM observations",
    })
    monkeypatch.setattr(pipeline, "run_analysis_loop", analyse)

    asyncio.run(pipeline._answer_question(original))

    # Only decomposition receives the original mixed request.
    decompose.assert_called_once_with(original)

    discover.assert_awaited_once_with(
        client,
        relevant,
        requirements,
    )

    generate_sql.assert_called_once()
    assert generate_sql.call_args.args[0] == relevant

    analyse.assert_called_once()
    assert analyse.call_args.kwargs["question"] == relevant

    connection.close.assert_called_once()

def test_missing_year_does_not_hide_invalid_year(monkeypatch):
    payload = {
        "status": "partially_supported",
        "requirements": [
            {
                **measurement(),
                "start_year": None,
                "end_year": "banana",
            }
        ],
        "relevant_question_part": (
            "What was Switzerland's GDP?"
        ),
    }

    mock_model_response(monkeypatch, json.dumps(payload))

    with pytest.raises(ValueError, match="Invalid year range"):
        llm_client.decompose_question("Example question")