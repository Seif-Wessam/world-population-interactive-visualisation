# SQL generation evaluation

This directory contains the evaluation framework for the World Bank AI analyst. Its purpose is to measure first-attempt SQL correctness, execution reliability and generation latency independently of the other stages of the analytical pipeline, before introducing task-specific model routing.

The benchmark reuses the production SQL generation prompt, validation guardrails and DuckDB execution engine. Reference answers are calculated independently in pandas from observations retrieved through the World Bank MCP. No LLM is treated as ground truth.

## Architecture

```mermaid
flowchart TD
    A[sql_benchmark_cases.json] --> B[prepare_sql_benchmark.py]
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
    K --> N[Reporting]
    L --> N
```

## Modules

| Module | Responsibility |
| --- | --- |
| `sql_benchmark_cases.json` | Defines questions, categories, manually selected indicators, countries, time ranges and reference calculation operations. |
| `prepare_sql_benchmark.py` | Retrieves observations and metadata through MCP, normalizes and validates them, calculates expected results in pandas and writes frozen fixtures. |
| `sql_benchmark.py` | Loads fixtures, iterates over models, questions and repetitions, times SQL generation, executes queries, compares results and writes structured logs. |
| `reevaluate_benchmark.py` | Offline rescoring of review cases using stored actual and expected results (proposed utility; no new inference required). |
| `benchmark_report.py` | Reporting layer for pandas summaries and interactive Plotly visualizations. |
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
python -m agentic_framework.evaluation.prepare_sql_benchmark
```

For each question, the preparation script retrieves all required datasets, validates their scope, combines observations and metadata, creates the analytical schema and calculates the reference answer in pandas. It does not call an LLM.

Each case directory under `fixtures/` contains:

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

Configure `MODELS` and `REPETITIONS` in `sql_benchmark.py`. Configure `HF_TOKEN` using the project's existing environment setup; never commit credentials.

```powershell
python -m agentic_framework.evaluation.sql_benchmark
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

The next experiment will evaluate these two models on 50 distinct questions, three repetitions each (300 attempts, 150 per model). The evaluator must first support equivalent result representations and preserve required ordering. See [decisions.md](decisions.md) for the full rationale and review evidence.

### 5. Report results

The `benchmark_report.py` module processes the structured JSONL
logs generated by `sql_benchmark.py` using pandas and Plotly.

Run the reporting module from the repository root:

```powershell
python -m agentic_framework.evaluation.benchmark_report `
    agentic_framework/evaluation/results/benchmark_20261206_144830.jsonl
```

The reporting module generates two artifacts alongside the original
benchmark results:

- `_summary.csv`: aggregated model performance statistics.
- `_report.html`: standalone interactive benchmark dashboard.

The dashboard can be opened directly in a browser without running
a Dash server:

```powershell
Invoke-Item agentic_framework/evaluation/results/benchmark_20261206_144830_report.html
```

#### Reporting metrics

The reporting module calculates:

- Confirmed correctness across all evaluation attempts.
- Unresolved results requiring manual review.
- SQL generation and execution failures.
- SQL execution success rate.
- Mean, median, standard deviation and p95 SQL generation latency.

#### Visualizations

The interactive Plotly dashboard provides:

- Mean SQL generation latency per model.
- Confirmed accuracy versus generation latency.
- SQL generation latency distribution.
- Mean latency per question and model.
- Correctness heatmap across models and questions.
- Evaluation status distribution.

The reporting module is independent of MCP, DuckDB and LLM
inference. Reports can be regenerated without additional API
requests or inference costs.

The same reporting module can be reused for subsequent benchmark
runs by supplying the corresponding JSONL file.

#### Manual verification

The original benchmark logs remain unchanged to preserve
experimental reproducibility.

Results marked as `review_required` may represent correct analytical
answers expressed through different column aliases or table
structures.

Manually verified results are documented in [decisions.md](decisions.md).
Until a manual review mechanism is integrated into the reporting
module, the generated dashboard reflects the original automated
evaluation statuses.

Unresolved reviews must be reported separately rather than silently
excluded from accuracy denominators.

## Scope and reproducibility

This framework evaluates the initial SQL generation stage, not
indicator discovery, question decomposition, corrective SQL loops
or final natural-language answer generation.

The benchmark does not establish end-to-end production accuracy
or latency.

Keep the following experimental conditions consistent across
model comparisons:

- SQL generation prompt.
- Frozen analytical datasets and reference results.
- DuckDB schema and SQL guardrails.
- Result comparison rules.
- Generation parameters and reasoning configuration.
- Provider routing and retry policy.
- Disabled automatic model fallback.

Hosted inference latency depends on provider infrastructure,
reasoning behavior and generated output length, in addition to
model architecture and parameter count.

Where practical, interleave model runs to reduce time-dependent
provider effects.

The initial screening evaluated six models across five questions
with three repetitions, resulting in 90 evaluation attempts.

Following manual verification, two models were shortlisted:

- Qwen/Qwen3-235B-A22B-Instruct-2507
- Qwen/Qwen3-Coder-30B-A3B-Instruct

Both achieved 15/15 correct results in the screening experiment.

The next experimental phase will evaluate these two models across
50 distinct analytical questions with three repetitions, resulting
in 300 evaluation attempts.

The extended benchmark will inform the decision to implement
task-specific model routing within the agentic framework.

See [decisions.md](decisions.md) for experimental findings, model
selection rationale and the extended evaluation methodology.