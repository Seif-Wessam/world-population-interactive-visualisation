import os

import pytest

from agentic_framework.llm_client import decompose_question
from agentic_framework.model_runtime import model_session


# Explicit opt-in: these tests make billable model calls.
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_SCOPE_LIVE") != "1",
        reason="Set RUN_SCOPE_LIVE=1 to run live scope regressions.",
    ),
]


BASE_QUESTION = (
    "How did Egypt's total population change between 2000 and 2023? "
    "Report the population in both years, the absolute change in "
    "people, and the percentage change. "
)


@pytest.mark.parametrize(
    "gdp_request,expected_status",
    [
        (
            "Also, what is the GDP of Egypt?",
            "needs_clarification",
        ),
        (
            "Also, what is the GDP of Egypt in 2023?",
            "partially_supported",
        ),
    ],
)
def test_population_gdp_and_unrelated_request(
    gdp_request,
    expected_status,
):
    question = (
        BASE_QUESTION
        + gdp_request
        + " Also, can you tell me how to bake a cake?"
    )

    with model_session():
        decision = decompose_question(question)

    assert decision["status"] == expected_status, decision

    if expected_status == "needs_clarification":
        assert decision["requirements"] == []
        assert decision["relevant_question_part"] is None
        return

    # Both relevant topics must survive decomposition.
    requirements = decision["requirements"]

    def mentions_gdp(text):
        text = text.casefold()
        return "gdp" in text or "gross domestic product" in text

    population = [
        item for item in requirements
        if "population" in item["metric"].casefold()
    ]
    gdp = [
        item for item in requirements
        if mentions_gdp(item["metric"])
    ]

    assert population, decision
    assert gdp, decision

    assert all(
        item["country_code"] == "EGY"
        for item in requirements
    ), decision

    # Accept either one population range or separate endpoints.
    for year in (2000, 2023):
        assert any(
            item["start_year"] <= year <= item["end_year"]
            for item in population
        ), decision

    assert all(
        item["start_year"] == 2023
        and item["end_year"] == 2023
        for item in gdp
    ), decision

    relevant = decision["relevant_question_part"].casefold()

    assert "population" in relevant, decision
    assert mentions_gdp(relevant), decision
    assert "2000" in relevant and "2023" in relevant, decision

    # Preserve the requested calculations.
    assert "absolute" in relevant, decision
    assert "percent" in relevant or "%" in relevant, decision

    # The unrelated task must not reach later stages.
    assert not any(
        word in relevant
        for word in ("cake", "recipe", "bake", "baking")
    ), decision