# Evaluation framework

Evaluation code is organized by analytical stage: `sql/` contains SQL-generation benchmarks and reporting, `discovery/` contains indicator generalisation evaluation, `integration/` contains multi-indicator and MCP-versus-S3 evaluations, and `cases/` holds reusable benchmark inputs. New decomposition evaluation code can live in `decomposition/`.

Existing generated SQL artifacts deliberately remain at `evaluation/fixtures/` and `evaluation/results/` (both ignored by Git), so previously frozen datasets and benchmark logs remain usable after this refactor. No regeneration or migration is required.

## SQL generation evaluation

This directory contains the evaluation framework for the World Bank AI analyst. Its purpose is to measure first-attempt SQL correctness, execution reliability and generation latency independently of the other stages of the analytical pipeline, before introducing task-specific model routing.

The benchmark reuses the production SQL generation prompt, validation guardrails and DuckDB execution engine. Reference answers are calculated independently in pandas from observations retrieved through the World Bank MCP. No LLM is treated as ground truth.

## Architecture

```mermaid
flowchart TD
    A[sql_benchmark_cases_50.json] --> B[prepare_sql_benchmark.py]
    M[World Bank MCP] --> B
    B --> C[Raw and normalized fixtures]
    B --> D[Independent pandas reference results]
    C --> E[sql_benchmark.py]
    D --> E
    E --> F[model_runtime.model_session]
    F --> G[llm_client.generate_sql]
    G --> H[analytics.execute_query]
    H --> I[sql_guard.validate_sql and DuckDB]
    I --> J[compare_results]
    D --> J
    J --> K[JSONL benchmark results]
    K --> L[Offline reevaluation]
    K --> N[Reporting - planned]
    L --> N
```

## Modules

| Module | Responsibility |
| --- | --- |
| `cases/sql_benchmark_cases.json` / `cases/sql_benchmark_cases_50.json` | Defines questions, categories, manually selected indicators, countries, time ranges and reference calculation operations. |
| `sql/benchmark_ground_truth.py` | Independent pandas reference calculations. |
| `sql/test_benchmark_ground_truth.py` | Offline reference-calculation tests. |
| `sql/prepare_sql_benchmark.py` | Retrieves observations and metadata through MCP, normalizes and validates them, calculates expected results in pandas and writes frozen fixtures. |
| `sql/sql_benchmark.py` | Loads fixtures, iterates over models, questions and repetitions, times SQL generation, executes queries, compares results and writes structured logs. |
| `reevaluate_benchmark.py` | Offline rescoring of review cases using stored actual and expected results (proposed utility; no new inference required). |
| `sql/benchmark_report.py` | Planned reporting layer for pandas summaries and interactive Plotly visualizations. |
| `decisions.md` | Records experiments, model selection rationale, limitations and routing decision criteria. |

The benchmark also imports the following production modules from `agentic_framework`:

- `main.py`: `retrieve_dataset()` and `verify_observation_scope()` retrieve and validate the requested source data.
- `mcp_client.py` and `transform.py`: MCP connection, retrieval and normalization.
- `analytics.py`: `create_connection()`, `get_schema()` and `execute_query()` prepare the database and execute validated SQL.
- `llm_client.py`: `generate_sql()` builds the production prompt and requests SQL.
- `model_runtime.py`: `model_session(selected_model=..., allow_fallback=False)` explicitly selects the model and prevents fallback during evaluation.
- `sql_guard.py`: validates generated SQL before execution.

## Workflow

### 1. Define benchmark cases

Each case specifies an ID, question, analytical category, selected datasets and an operation used by the independent reference calculator. Dataset selection is specified manually so that indicator discovery errors cannot contaminate SQL-generation measurements.

### 2. Prepare frozen fixtures

From the repository root, with the project dependencies installed:

```powershell
python -m agentic_framework.evaluation.sql.prepare_sql_benchmark
```

For each question, the preparation script retrieves all required datasets, validates their scope, combines observations and metadata, creates the analytical schema and calculates the reference answer in pandas. It does not call an LLM.

Each case directory under `fixtures/extended_v1/` contains:

```text
context.json
raw_0.json
metadata_0.json
observations.parquet
indicators.parquet
expected.parquet
```

Additional raw and metadata files are produced for questions requiring multiple datasets. Preserve these fixtures across model comparisons; regenerating them may change the source data or schema.

### 3. Run the benchmark

Configure `MODELS` and `REPETITIONS` in `sql/sql_benchmark.py`. Configure `HF_TOKEN` using the project's existing environment setup; never commit credentials.

```powershell
python -m agentic_framework.evaluation.sql.sql_benchmark
```

For each model, question and repetition, the benchmark loads the frozen context, creates a DuckDB connection, explicitly selects the model with fallback disabled, times `generate_sql()`, validates and executes the query, and compares the returned data with the reference result. Each attempt is appended to a timestamped `results/benchmark_*.jsonl` file.

Only SQL generation is included in the generation latency metric; MCP retrieval, fixture loading, database initialization, execution and comparison are excluded. Provider retries remain included. Execution latency is recorded separately.

### 4. Interpret and review results

Each record includes model, question ID, category, repetition, timestamp, generated SQL, generation and execution latencies, execution validity, correctness status, actual and expected results, and errors.

| Status | Interpretation |
| --- | --- |
| `correct` | Result matches the independent reference under the comparison rules. |
| `incorrect` | Comparable result differs from the reference. |
| `review_required` | Result layout or aliases require further inspection; not automatically incorrect. |
| `sql_generation_failed` | SQL generation failed, including empty responses or API errors. |
| `sql_execution_failed` | Generated SQL was rejected during validation or failed execution. |

The initial comparator is limited: equivalent aliases and table layouts may need manual review, and ordered questions must preserve their required ordering. Review cases should be resolved using consistent, tested rules across models. Original logs must remain unchanged; offline rescoring should produce a separate result file.

### Initial screening outcome (2026-12-06)

The six-model screening run evaluated five distinct questions three times per model (90 attempts). After manual review of all outstanding cases for the two shortlisted models, both the production Qwen3-235B-A22B-Instruct-2507 and Qwen3-Coder-30B-A3B-Instruct achieved 15/15 correct results and 15/15 successful executions in this run. Their mean SQL generation latencies were 4.145 s and 1.075 s, respectively (approximately 3.85x speedup, or 74.1% lower latency for Coder).

Manual review resolved three Coder Q02 results and one baseline Q02 result with equivalent column aliases, plus one baseline Q05 result with an equivalent wide rather than country-per-row layout. The original automated logs remain unchanged. The other models' review cases remain unresolved. A separate earlier baseline smoke test had one genuine SQL syntax failure out of five attempts.

### Extended benchmark outcome (2026-12-06)

The extended run (`benchmark_20261206_170942.jsonl`) completed 300 attempts, using 50 questions and three repetitions per shortlisted model. Mean SQL generation latency was 6.738 s for 235B and 0.982 s for Coder (6.86x speedup). Execution success was 96.00% and 95.33%, respectively. Provisional reviewed correctness was 94.67% and 88.67%; raw automated correctness was 92/150 and 83/150. The dashboard reports raw statuses, not adjudicated accuracy. Coder is selected for stage-specific routing implementation and local/preproduction validation, not unconditional production release. See [decisions.md](decisions.md) for failure analysis, limitations and the five-run local baseline.

### 5. Report results

Load the JSONL file into pandas:

```python
import pandas as pd

df = pd.read_json("path/to/benchmark.jsonl", lines=True)
print(pd.crosstab(df["model"], df["status"]))
print(df.groupby("model")["sql_latency_seconds"].agg(["mean", "median", "count"]))
```

The planned reporting module will summarize confirmed correctness, unresolved reviews, generation and execution failure rates, mean/median/p95 latency, and per-question/category performance. Report unresolved reviews separately rather than silently excluding them from accuracy denominators. Compare latencies for all attempts and successful attempts separately.

## Scope and reproducibility

This evaluates the initial SQL generation stage, not indicator discovery, question decomposition, corrective SQL loops or the final natural-language answer. The benchmark does not establish end-to-end production accuracy or latency.

Keep the prompt, fixtures, guardrails, comparison rules and generation configuration fixed across comparisons. Record model IDs, provider/routing configuration, reasoning settings, retry policy, benchmark version and run timestamps. Hosted inference latency depends on provider infrastructure as well as model architecture. For future experiments, interleave model runs where practical to reduce time-dependent provider effects.

See [decisions.md](decisions.md) for the initial screening results and the planned 50-question experiment.

## Current configuration and reproduction

Both preparation and execution currently use `cases/sql_benchmark_cases_50.json` and `fixtures/extended_v1/`. The runner selects the two shortlisted models and three repetitions in Python; the TOML configuration is deferred. For a fresh preparation, run the offline tests first:

```powershell
python -m pytest agentic_framework/evaluation/sql/test_benchmark_ground_truth.py -q
python -m agentic_framework.evaluation.sql.prepare_sql_benchmark
python -m agentic_framework.evaluation.sql.sql_benchmark
```

Do not regenerate existing frozen fixtures for an exact repeat of the original experiment. Preparation requires MCP connectivity and Parquet support; generation requires the configured Hugging Face credentials. The original screening case file is retained; reproducing screening requires selecting that case file, a separate fixture directory and the six original models. Archive the raw JSONL, fixture snapshots and experiment configuration outside Git; the generated directories are ignored. The offline rescoring utility remains proposed, and the comparator still has limitations with indicator identity, aliases and required row ordering.


## Production deployment outcome — December 2026

The SQL generation benchmark has informed the implementation and deployment of task-specific model routing.

Qwen3-Coder-30B-A3B-Instruct now handles initial SQL generation, while Qwen3-235B-A22B-Instruct-2507 remains the primary general-purpose model.

Observed SQL generation latency:

- Offline benchmark: 6.738 s to 0.982 s mean.
- Local application: 7.846 s to 1.131 s mean.
- AWS preproduction: 5.228 s to 1.148 s median.
- AWS production: 1.091 s mean across eight routed requests.

Local measured pipeline latency decreased by approximately 39.8%.

The benchmark remains independent of production routing through explicit model selection and disabled fallback.

The observed latency improvements do not establish general model correctness equivalence. See [decisions.md](decisions.md) for experimental methodology, correctness limitations, latency variability, deployment validation and rollback instructions.