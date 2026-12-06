# Evaluation decisions

## 2026-12-06 — Initial screening and candidate selection

**Status:** Initial screening completed. Historical record; see the extended experiment below for the subsequent routing decision.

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

## 2026-12-06 — Extended SQL-generation benchmark

**Status:** Completed; Coder selected for routing implementation and integration validation, not unconditional production release.

Source run: `benchmark_20261206_170942.jsonl`. The extended benchmark uses `sql_benchmark_cases_50.json`, frozen fixtures under `fixtures/extended_v1/`, and independent pandas reference calculations in `benchmark_ground_truth.py`. The two shortlisted models each attempted 50 questions three times (300 attempts, 150 per model). Five questions were reused from screening; the remaining 45 were new. Fallback was disabled, the production SQL prompt and guardrails were retained, and both models used the same frozen contexts. The runner evaluated models sequentially rather than interleaving them, so time-dependent provider effects cannot be excluded.

During fixture preparation, Q09, Q16, Q21 and Q45 were replaced to avoid unsupported urban/rural disaggregation. Their analytical operations and categories were preserved. Production normalization was not relaxed for the benchmark.

### Results

| Metric | 235B-A22B | Coder 30B-A3B |
| --- | ---: | ---: |
| Attempts | 150 | 150 |
| Automatically correct | 92 | 83 |
| Automatically incorrect | 4 | 7 |
| Review required | 48 | 53 |
| SQL execution failures | 5 | 7 |
| SQL generation failures | 1 | 0 |
| Execution success | 144/150 (96.00%) | 143/150 (95.33%) |
| Reviewed correct (provisional) | 142/150 (94.67%) | 133/150 (88.67%) |
| Mean SQL generation latency (s) | 6.738 | 0.982 |
| Median (s) | 3.621 | 0.918 |
| P95 (s) | 10.862 | 1.379 |
| Maximum (s) | 234.267 | 2.907 |

Raw counts and latency statistics were recomputed from the original JSONL. The reviewed counts are the previous adjudication totals, not a fresh exhaustive audit of every automatically accepted result. A per-attempt adjudication manifest has not yet been persisted; preserve the distinction between the automated dashboard and these provisional reviewed scores. The original logs remain unchanged.

Coder achieved approximately 6.86x mean generation speedup (85.4% lower latency) and a 6-percentage-point lower provisional correctness rate. The latency metric includes provider retries and failed attempts. The 235B model experienced a 234.267-second outlier; even excluding that attempt its mean was approximately 5.21 seconds. These measurements characterize the hosted inference configurations, not intrinsic model speed.

### Failure analysis and evaluator limitations

- Q21/Q26: Coder confused percentage-point differences with relative percentage changes in four attempts.
- Q37: all three Coder outputs omitted the country identifier despite returning the numerical values; one baseline output omitted requested percentage changes.
- Q44: all three Coder attempts mixed indicator identities in percentage-change calculations; two baseline attempts were rejected for unauthorized table combinations.
- Q48: all three Coder attempts and one baseline attempt generated prohibited nested SELECTs.
- Q05/Q06/Q31: four Coder execution failures involved unauthorized LAG, trailing Markdown, or nested SELECTs.
- Other baseline failures included Q30 provider unavailability, Q31 incorrect year attribution, and Q50 nested SELECTs.
- Q41: both models returned correct year/indicator/value combinations in all three repetitions, but the comparator sorted by year without indicator identity, creating six false negatives. Equivalent aliases and wide/long layouts also triggered reviews. Required ranking order is not consistently enforced by the comparator.

Execution success is not semantic correctness. The 50 questions and three correlated repetitions do not establish general model equivalence. No acceptance threshold was preregistered. Future evaluation should retain a per-attempt review manifest, strengthen semantic comparisons and include new held-out cases. The current benchmark isolates initial SQL generation; it does not measure corrective loops, decomposition or final answers.

### Decision: implement task-specific SQL routing

Select `Qwen/Qwen3-Coder-30B-A3B-Instruct` for initial SQL generation in a separate `feature/sql-model-routing` branch. Keep `Qwen/Qwen3-235B-A22B-Instruct-2507` as the primary model for other stages and retain the existing general fallback policy. Introduce an optional SQL-specific model configuration, scoped to initial generation; when unset, preserve the existing runtime behavior. Define and test the recovery path for Coder failures without leaking model selection into subsequent calls. Keep production guardrails unchanged. Improve percentage-point, country identity and multi-indicator handling, and validate with new cases before deployment. Valid but semantically incorrect SQL cannot be reliably detected by syntax guardrails alone.

## 2026-12-06 — Local pre-routing baseline

**Status:** Five local runs collected; routed measurements pending.

Source: local Dash console log, 22:36–22:37 CET, 6 December 2026. Application started using `python -m dash_app.app`; baseline branch reported as `main` in the experimental workflow. Record the exact commit SHA and effective model environment before comparison; these are not emitted in the supplied logs. The analytical scope was Egypt total population, 2000–2023, with absolute and percentage change. All five logged SQL statements implement equivalent endpoint calculations; final numerical outputs are not included in the console extract.

| Stage (seconds) | Run 1 | Run 2 | Run 3 | Run 4 | Run 5 | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Decomposition | 4.353 | 2.507 | 1.689 | 4.468 | 4.264 | 3.456 |
| Indicator discovery | 3.653 | 3.409 | 4.618 | 3.633 | 3.714 | 3.805 |
| Retrieval | 0.555 | 0.600 | 0.507 | 0.584 | 3.495 | 1.148 |
| Dataset normalization | 0.005 | 0.002 | 0.003 | 0.002 | 0.002 | 0.003 |
| Metadata normalization | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Scope verification | 0.001 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Schema retrieval | 0.015 | 0.013 | 0.013 | 0.013 | 0.012 | 0.013 |
| SQL generation | 6.463 | 5.706 | 8.025 | 5.720 | 13.316 | 7.846 |
| Analysis loop | 4.177 | 3.034 | 2.777 | 3.561 | 2.450 | 3.200 |
| Total measured stages | 19.222 | 15.271 | 17.632 | 17.981 | 27.253 | 19.472 |

SQL generation represented 40.3% of the mean measured-stage sum. The nested LLM request timing is excluded to avoid double counting decomposition. The sum is not an independently measured end-to-end wall-clock latency. Run 1 is the first recorded request (a local cold request only if the process was freshly started); application startup and Lambda cold-start overhead are not measured. Runs 2–5 averaged 19.534 seconds in measured stages and 8.192 seconds in SQL generation.

### Release validation plan

1. Complete evaluation documentation, verify regression tests, archive frozen fixtures and raw logs outside Git, and merge benchmarking into `main` without deploying production.
2. Create `feature/sql-model-routing`, implement stage-scoped selection and test context restoration, disabled routing, provider failures and existing fallback behavior.
3. Repeat the same exact baseline question five times locally with routing enabled. Keep the environment and other stages fixed; record commit, model IDs, actual answers, correction attempts, timings and first/warm request classification. If the merged baseline differs materially, repeat the control on the same code with routing disabled.
4. Repeat the five control and five routed requests on equivalent AWS preproduction infrastructure. Separate actual Lambda cold starts from warm requests and compare measured stage sums plus independent wall-clock latency where available.
5. Verify known failure categories and new held-out questions; require correct outputs for the integration smoke tests and no regression in fallback/guardrail behavior before release. Record observed latency improvements, not projected savings.
6. Merge and manually deploy production only after validation; run production smoke tests and retain a rollback path.

Centralizing evaluation settings in `evaluation_config.toml`, fixture resumption and general-purpose stage evaluation are deferred to a separate change.
