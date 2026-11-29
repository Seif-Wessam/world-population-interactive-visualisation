import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agentic_framework import llm_client


POP = {
    "metric": "total population",
    "country_code": "EGY",
    "start_year": 2000,
    "end_year": 2023,
}

LIFE = {
    "metric": "life expectancy at birth, total (years)",
    "country_code": "EGY",
    "start_year": 2000,
    "end_year": 2023,
}


def supported(requirements):
    """Construct a valid supported decision."""
    return {
        "status": "supported",
        "requirements": requirements,
        "relevant_question_part": None,
    }


def respond(monkeypatch, payload):
    """Replace the actual model entry point."""
    completion = Mock(
        return_value=SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=payload)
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


def test_decompose_one_indicator(monkeypatch):
    expected = supported([POP])
    respond(monkeypatch, json.dumps(expected))

    actual = llm_client.decompose_question(
        "Egypt's population from 2000 to 2023"
    )

    assert actual == expected


def test_decompose_two_indicators(monkeypatch):
    expected = supported([POP, LIFE])
    respond(monkeypatch, json.dumps(expected))

    actual = llm_client.decompose_question(
        "Compare Egypt's population and life expectancy "
        "from 2000 to 2023"
    )

    assert actual == expected


def test_decompose_removes_duplicates(monkeypatch):
    respond(monkeypatch, json.dumps(supported([POP, POP])))

    actual = llm_client.decompose_question(
        "Population change in Egypt from 2000 to 2023"
    )

    assert actual == supported([POP])


@pytest.mark.parametrize(
    "payload,error",
    [
        (
            "{}",
            "Expected status, requirements, and relevant_question_part",
        ),
        (
            "not json",
            "Invalid decomposition response",
        ),
        (
            "[]",
            "Expected status, requirements, and relevant_question_part",
        ),
        (
            json.dumps(supported([{"metric": "population"}])),
            "Invalid country code",
        ),
        (
            json.dumps(supported([
                {**POP, "country_code": "Egypt"}
            ])),
            "Invalid country code",
        ),
        (
            json.dumps(supported([
                {**POP, "start_year": 2025, "end_year": 2020}
            ])),
            "Invalid year range",
        ),
        (
            json.dumps(supported([
                {**POP, "start_year": True}
            ])),
            "Invalid year range",
        ),
        (
            json.dumps(supported([
                {**POP, "metric": ""}
            ])),
            "Missing measurement description",
        ),
        (
            json.dumps(supported([POP] * 6)),
            "Expected between 1 and 5 measurements",
        ),
    ],
)
def test_invalid_decompositions(monkeypatch, payload, error):
    respond(monkeypatch, payload)

    with pytest.raises(ValueError, match=error):
        llm_client.decompose_question("Example question")


def test_decomposition_preserves_qualifier(monkeypatch):
    qualified = {
        "metric": (
            "unemployment, total, modeled ILO estimate "
            "(% of total labor force)"
        ),
        "country_code": "CHE",
        "start_year": 2010,
        "end_year": 2023,
    }

    respond(
        monkeypatch,
        json.dumps(supported([qualified])),
    )

    result = llm_client.decompose_question(
        "Swiss modeled ILO unemployment, 2010-2023"
    )

    assert result["requirements"][0]["metric"] == qualified["metric"]


def test_decomposition_uses_original_question(monkeypatch):
    completion = respond(
        monkeypatch,
        json.dumps(supported([POP])),
    )

    question = "Egypt's total population between 2000 and 2023"

    llm_client.decompose_question(question)

    completion.assert_called_once()

    messages = completion.call_args.kwargs["messages"]
    user_messages = [
        message for message in messages
        if message["role"] == "user"
    ]

    assert user_messages == [
        {"role": "user", "content": question}
    ]