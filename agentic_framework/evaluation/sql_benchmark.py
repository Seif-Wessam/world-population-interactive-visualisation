import json
from pathlib import Path
from time import perf_counter
from datetime import datetime, timezone

import pandas as pd

from agentic_framework.llm_client import generate_sql

from agentic_framework.model_runtime import model_session

from agentic_framework.analytics import (
    create_connection,
    execute_query,
    get_schema,
)


BASE_DIR = Path(__file__).parent

CASES_PATH = BASE_DIR / "sql_benchmark_cases.json"
FIXTURES_DIR = BASE_DIR / "fixtures"
RESULTS_DIR = BASE_DIR / "results"

APPROVED_TABLES = {"observations", "indicators"}

MODELS = [
    "Qwen/Qwen3-235B-A22B-Instruct-2507",
    "LiquidAI/LFM3-1.7B",
    "meta-llama/Llama-3.2-3B-Instruct",
    "google/gemma-3-4b-it",
    "Qwen/Qwen3-Coder-30B-A3B-Instruct",
    "Qwen/Qwen3.5-9B",
]

REPETITIONS = 3

def load_fixture(case_id):

    case_dir = FIXTURES_DIR / case_id

    context = json.loads(
        (case_dir / "context.json").read_text(
            encoding="utf-8"
        )
    )

    observations = pd.read_parquet(
        case_dir / "observations.parquet"
    )

    indicators = pd.read_parquet(
        case_dir / "indicators.parquet"
    )

    expected = pd.read_parquet(
        case_dir / "expected.parquet"
    )

    return context, observations, indicators, expected

def compare_results(actual, expected):

    actual = actual.copy()
    expected = expected.copy()

    actual.columns = [
        str(column).strip().lower()
        for column in actual.columns
    ]

    # Single numerical result: column aliases do not matter.
    if expected.shape == (1, 1):

        if actual.shape == (1, 1):
            actual.columns = expected.columns

        else:
            return "review_required"

    aliases = {
        "value": [
            "population",
            "total_population",
            "gdp_per_capita",
        ],
        "mean": [
            "average",
            "avg_life_expectancy",
            "average_life_expectancy",
        ],
        "country_iso3": [
            "country",
            "country_code",
        ],
        "start_value": [
            "gdp_per_capita_2010",
            "gdp_2010",
            "value_2010",
        ],
        "end_value": [
            "gdp_per_capita_2023",
            "gdp_2023",
            "value_2023",
        ],
        "absolute_change": [
            "population_change",
            "absolute_increase",
            "population_increase",
        ],
        "percentage_change": [
            "percent_change",
            "pct_change",
            "percentage_increase",
        ],
    }

    for target in expected.columns:

        if target in actual.columns:
            continue

        matches = [
            alias
            for alias in aliases.get(target, [])
            if alias in actual.columns
        ]

        if len(matches) == 1:

            actual = actual.rename(
                columns={matches[0]: target}
            )

    if not set(expected.columns).issubset(
        actual.columns
    ):
        return "review_required"

    actual = actual[expected.columns]

    sort_columns = [
        column
        for column in ["country_iso3", "year"]
        if column in expected.columns
    ]

    if sort_columns:

        actual = actual.sort_values(sort_columns)
        expected = expected.sort_values(sort_columns)

    try:

        pd.testing.assert_frame_equal(
            actual.reset_index(drop=True),
            expected.reset_index(drop=True),
            check_dtype=False,
            check_exact=False,
            rtol=1e-8,
            atol=1e-6,
        )

        return "correct"

    except AssertionError:

        return "incorrect"


def evaluate_sql_question(
    model,
    case_id,
    repetition=1,
):

    context, observations, indicators, expected = (
        load_fixture(case_id)
    )

    result = {
        "model": model,
        "question_id": case_id,
        "question": context["question"],
        "category": context["category"],
        "repetition": repetition,
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "sql": None,
        "sql_latency_seconds": None,
        "execution_latency_seconds": None,
        "sql_valid": False,
        "correct": None,
        "status": None,
        "actual_results": None,
        "expected_results": json.loads(
            expected.to_json(orient="records")
        ),
        "error": None,
    }

    con = create_connection({
        "observations": observations,
        "indicators": indicators,
    })

    stage = "sql_generation"

    try:

        schema = get_schema(
            con,
            APPROVED_TABLES,
        )

        if schema != context["schema"]:
            raise ValueError(
                "Fixture schema has changed."
            )

        # 1. Generate SQL and measure latency.

        with model_session(
            selected_model=model,
            allow_fallback=False,
        ):

            start = perf_counter()

            try:

                sql = generate_sql(
                    question=context["question"],
                    schema=context["schema"],
                    selections=context["selections"],
                )

            finally:

                result["sql_latency_seconds"] = (
                    perf_counter() - start
                )

        result["sql"] = sql

        # 2. Validate and execute SQL.

        stage = "sql_execution"

        start = perf_counter()

        try:

            actual = execute_query(
                con,
                sql,
                APPROVED_TABLES,
            )

        finally:

            result["execution_latency_seconds"] = (
                perf_counter() - start
            )

        result["sql_valid"] = True

        result["actual_results"] = json.loads(
            actual.to_json(orient="records")
        )

        # 3. Compare with independent ground truth.

        stage = "result_comparison"

        comparison = compare_results(
            actual,
            expected,
        )

        result["status"] = comparison

        if comparison == "correct":
            result["correct"] = True

        elif comparison == "incorrect":
            result["correct"] = False

    except Exception as exc:

        result["status"] = f"{stage}_failed"

        result["correct"] = False

        result["error"] = (
            f"{type(exc).__name__}: {exc}"
        )

    finally:

        con.close()

    return result


def run_benchmark():

    cases = json.loads(
        CASES_PATH.read_text(encoding="utf-8")
    )

    RESULTS_DIR.mkdir(exist_ok=True)

    run_id = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S")

    results_path = (
        RESULTS_DIR / f"benchmark_{run_id}.jsonl"
    )

    answers = []

    for model in MODELS:

        for case in cases:

            for repetition in range(
                1, REPETITIONS + 1
            ):

                print(
                    f"\nEvaluating {model} "
                    f"| {case['id']} "
                    f"| repetition {repetition}",
                    flush=True,
                )

                result = evaluate_sql_question(
                    model=model,
                    case_id=case["id"],
                    repetition=repetition,
                )

                answers.append(result)

                with results_path.open(
                    "a",
                    encoding="utf-8",
                ) as file:

                    file.write(
                        json.dumps(result) + "\n"
                    )

                print(
                    f"Status: {result['status']}"
                )

                print(
                    "Latency:",
                    result["sql_latency_seconds"],
                )

    df = pd.DataFrame(answers)

    print("\nBENCHMARK RESULTS")

    print(
        df[
            [
                "question_id",
                "model",
                "sql_latency_seconds",
                "sql_valid",
                "status",
            ]
        ].to_string(index=False)
    )

    print(f"\nResults saved to: {results_path}")

    return df


if __name__ == "__main__":
    run_benchmark()