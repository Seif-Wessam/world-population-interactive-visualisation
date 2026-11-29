import asyncio
import json

from types import SimpleNamespace
from unittest.mock import Mock

from agentic_framework import llm_client
from agentic_framework.sql_guard import validate_sql
from agentic_framework import discovery


QUESTION = (
    "How did Egypt's population and life expectancy "
    "evolve between 2000 and 2023?"
)

REQUIREMENTS = [
    {
        "metric": "total population",
        "country_code": "EGY",
        "start_year": 2000,
        "end_year": 2023,
    },
    {
        "metric": "life expectancy at birth, total",
        "country_code": "EGY",
        "start_year": 2000,
        "end_year": 2023,
    },
]


def supported(requirements):
    return {
        "status": "supported",
        "requirements": requirements,
        "relevant_question_part": None,
    }


def respond(monkeypatch, decision):
    completion = Mock(
        return_value=SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=json.dumps(decision)
                    )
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


def test_decomposition_two_measurements(monkeypatch):
    expected = supported(REQUIREMENTS)
    respond(monkeypatch, expected)

    actual = llm_client.decompose_question(QUESTION)

    assert actual == expected


def test_decomposition_removes_duplicates(monkeypatch):
    respond(
        monkeypatch,
        supported([REQUIREMENTS[0], REQUIREMENTS[0]]),
    )

    actual = llm_client.decompose_question(QUESTION)

    assert actual == supported([REQUIREMENTS[0]])


def test_discovery_processes_both_requirements(monkeypatch):
    calls = []

    async def fake_discover(client, requirement, question):
        calls.append((requirement, question))

        indicator = (
            "WB_WDI_SP_POP_TOTL"
            if requirement["metric"] == "total population"
            else "WB_WDI_SP_DYN_LE00_IN"
        )

        return {
            **requirement,
            "database_id": "WB_WDI",
            "indicator_id": indicator,
        }

    monkeypatch.setattr(
        discovery,
        "discover_single_indicator",
        fake_discover,
    )

    selections = asyncio.run(
        discovery.discover_indicators(
            client=None,
            question=QUESTION,
            requirements=REQUIREMENTS,
        )
    )

    assert calls == [
        (requirement, QUESTION)
        for requirement in REQUIREMENTS
    ]

    assert len(selections) == 2

    assert {
        item["indicator_id"] for item in selections
    } == {
        "WB_WDI_SP_POP_TOTL",
        "WB_WDI_SP_DYN_LE00_IN",
    }


def test_two_indicator_sql_is_allowed():
    sql = """
        SELECT
            year,
            MAX(
                CASE
                    WHEN indicator_id = 'POP'
                    THEN value
                END
            ) AS population,
            MAX(
                CASE
                    WHEN indicator_id = 'LIFE'
                    THEN value
                END
            ) AS life_expectancy
        FROM observations
        WHERE country_iso3 = 'EGY'
          AND indicator_id IN ('POP', 'LIFE')
        GROUP BY year
        ORDER BY year
        LIMIT 1000
    """

    allowed = {
        "observations": {
            "indicator_id",
            "country_iso3",
            "year",
            "value",
        },
        "indicators": {
            "indicator_id",
            "database_id",
            "name",
            "unit",
            "definition",
            "periodicity",
        },
    }

    validated = validate_sql(sql, allowed)

    assert validated
