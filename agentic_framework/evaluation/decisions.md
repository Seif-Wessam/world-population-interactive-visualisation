# Evaluation decisions

## 2026-12-06 — Initial screening and candidate selection

**Status:** Initial screening completed; extended evaluation planned. No production routing decision has been made.

### Motivation

The AI analyst currently uses `Qwen/Qwen3-235B-A22B-Instruct-2507`, a mixture-of-experts model with 235B total and 22B active parameters. `Qwen/Qwen3.5-9B` has been used as a fallback. Since SQL generation receives a constrained question, database schema and selected datasets, a specialized model may achieve comparable correctness with lower latency.

The objective is to determine whether SQL generation can be delegated to a faster model without materially degrading reliability. Model size alone is not sufficient evidence for a routing decision.

### Initial experiment

Five distinct questions covered single-value retrieval, time series, aggregation, temporal change and multi-country comparison. Reference results were calculated independently in pandas using frozen MCP observations.

The initial production-model smoke test returned four correct results and one SQL syntax failure. The SQL guardrail correctly rejected the malformed query. A subsequent screening experiment evaluated six models on the same five questions, three times each:

**6 models × 5 questions × 3 repetitions = 90 evaluation attempts.**

Source run: `benchmark_20261206_144830.jsonl`.

| Model | Confirmed correct | Review required | Failed | Mean SQL latency (s) |
| --- | ---: | ---: | ---: | ---: |
| `Qwen/Qwen3-235B-A22B-Instruct-2507` | 13 | 2 | 0 | 4.145 |
| `LiquidAI/LFM3-1.7B` | 7 | 4 | 4 | 7.646 |
| `meta-llama/Llama-3.2-3B-Instruct` | 0 | 0 | 15 | 7.039 |
| `google/gemma-3-4b-it` | 2 | 9 | 4 | 2.702 |
| `Qwen/Qwen3-Coder-30B-A3B-Instruct` | 12 | 3 | 0 | 1.075 |
| `Qwen/Qwen3.5-9B` | 8 | 4 | 3 | 0.662 |

These are the original automated screening statuses. Review cases are unresolved, not incorrect. Latency includes failed attempts. The LiquidAI run was affected by reasoning behavior: some responses exhausted the generation budget without returning SQL. Consequently, this run does not establish its non-thinking performance.

### Manual adjudication of both shortlisted models

All three Coder review cases concerned the Swiss GDP-per-capita time series (Q02). Inspection of the generated SQL and stored results confirmed that the nine annual values and year ordering matched the independent reference in all three repetitions. The only discrepancy was the output alias (`gdp_per_capita_current_us_dollars` or `gdp_per_capita_usd` instead of `value`).

The two outstanding baseline results were also inspected:

| Model | Case / repetition | Discrepancy | Manual verdict |
| --- | --- | --- | --- |
| Coder 30B-A3B | Q02 / 1, 2, 3 | GDP-per-capita aliases differ from `value` | Correct (all three) |
| 235B-A22B | Q02 / 2 | `gdp_per_capita_usd` instead of `value`; all nine years and values match | Correct |
| 235B-A22B | Q05 / 3 | One wide row with six country-specific measures rather than two rows keyed by country | Correct |

For Q05, all six returned values match the independent reference exactly:

| Country | GDP per capita 2010 (USD) | GDP per capita 2023 (USD) | Percentage change |
| --- | ---: | ---: | ---: |
| EGY | 2455.081946 | 3456.789652 | 40.8013959629 |
| FRA | 40694.82117 | 44700.138418 | 9.8423266962 |

The generated SQL uses conditional aggregation for each country and year, and the output contains all requested measurements. The layout difference is not an analytical error.

**Post-review screening results for the shortlisted models:**

| Metric | 235B-A22B | Coder 30B-A3B |
| --- | ---: | ---: |
| Automated correct | 13/15 | 12/15 |
| Manually confirmed additional correct | 2 | 3 |
| Final confirmed correct | 15/15 (100%) | 15/15 (100%) |
| Remaining reviews | 0 | 0 |
| Execution success | 15/15 | 15/15 |
| Mean SQL latency (s) | 4.145 | 1.075 |
| Median SQL latency (s) | 3.374 | 0.922 |

Both models achieved identical observed correctness on these five questions across three repetitions. This does not establish general equivalence. The earlier standalone baseline smoke-test failure remains a separate genuine failure and is not included in the 90-attempt screening statistics. Other models' review cases have not been fully adjudicated; their final accuracy may be higher than the automated counts suggest. The manual verdicts are documented here without modifying the original logs.

### Decision: advance two models

Advance the following candidates to the extended benchmark:

1. `Qwen/Qwen3-235B-A22B-Instruct-2507` — current production baseline; all 15 screening queries executed successfully and were confirmed correct after manual review.
2. `Qwen/Qwen3-Coder-30B-A3B-Instruct` — coding-specialized mixture-of-experts model with 30B total and 3B active parameters; all 15 screening queries executed successfully and all results were confirmed correct after manual review.

The Coder model's mean SQL generation latency was 1.075 seconds versus 4.145 seconds for the baseline, corresponding to approximately 3.85x speedup or 74.1% lower generation latency in this run. These figures are observations of the hosted configurations, not intrinsic model-speed measurements or end-to-end production improvements.

The existing 9B fallback was faster (0.662 seconds mean) but failed all three repetitions of the multi-country question. It is therefore not selected for the next SQL-generation comparison. This does not establish that it is unsuitable as a general fallback for other pipeline stages, nor does it change the existing production fallback policy.

The other candidates are not advanced in this phase, based on their observed execution failures, unresolved results and/or latency. This is a screening decision, not a general ranking of the models.

## Next experiment — 50-question comparison

**Status:** Planned.

Evaluate the two selected models on 50 distinct analytical questions, including the initial cases where useful and a wider range of held-out questions. Repeat each question three times for each model:

**2 models × 50 distinct questions × 3 repetitions = 300 planned SQL-generation attempts.**

This is 150 attempts per model, not 300 distinct questions. Provider retries may increase the actual number of API calls.

Proposed coverage:

| Category | Questions |
| --- | ---: |
| Single-value retrieval | 8 |
| Time series | 6 |
| Temporal change | 10 |
| Aggregation and extrema | 8 |
| Multi-country analysis | 6 |
| Multi-indicator analysis | 8 |
| Missing observations and edge cases | 4 |
| **Total** | **50** |

Before running the extended experiment:

- The shortlisted models' screening reviews are resolved. Strengthen the comparator with tests for equivalent aliases, wide versus country-per-row layouts, missing values and ordered results. Use case-specific semantic mappings rather than blindly matching numerical values or column positions. Preserve the original logs and apply consistent review rules to all models.
- Freeze the new cases, selected datasets, independent references, production prompt and guardrails before evaluation; record configuration and fixture versions.
- Verify model-specific request compatibility and reasoning settings. Disable fallback for both models; record provider routing and retries.
- Interleave the models where practical, retain original logs, and record first-attempt correctness and latency using the same definitions for both candidates.
- Define acceptable correctness and reliability criteria before inspecting the extended results. Do not tune on held-out cases and then report them as independent validation.

Analyze confirmed accuracy, unresolved reviews, execution success, failure modes, per-category consistency, and mean/median/p95 latency. Use paired comparisons by question and account for the three repeated observations per question; do not treat all 150 attempts per model as independent questions. Build the pandas/Plotly report from the saved logs.

## Routing implementation — conditional next step

The extended benchmark will provide evidence to decide whether the Coder model should handle initial SQL generation while the 235B model remains available for other analytical stages and potentially for recovery.

A possible routing design is:

```mermaid
flowchart TD
    A[Existing decomposition and discovery] --> B[Validated analytical context]
    B --> C[Candidate SQL generation model]
    C --> D[Existing SQL guard and DuckDB]
    D --> E{Execution succeeds?}
    E -->|Yes| F[Existing analytical controller]
    E -->|No| G[Existing correction or recovery path]
    G --> F
```

This is a proposed architecture, not an implemented change. Execution success alone does not establish semantic correctness. The final model and fallback policy will depend on extended benchmark results, integration tests, and end-to-end preproduction measurements, including whether additional correction attempts erase the latency benefit. Production routing should only change after these checks.
