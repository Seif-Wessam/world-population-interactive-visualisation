# Evaluation decisions

## 2026-12-06 - Initial screening and candidate selection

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

## 2026-12-06 - Extended SQL-generation benchmark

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

## 2026-12-06 - Local pre-routing baseline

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



## 2026-12-06 - SQL model routing: implementation and production release

**Status:** Deployed to production; routing and latency verified.

### Implementation

Task-specific model routing was introduced through `feature/sql-model-routing`.

The implementation retains the existing question-level ContextVar architecture and introduces a temporary nested model session exclusively for initial SQL generation.

Production configuration:

- `MODEL_NAME=Qwen/Qwen3-235B-A22B-Instruct-2507`
- `FALLBACK_MODEL_NAME=Qwen/Qwen3.5-9B`
- `SQL_MODEL_NAME=Qwen/Qwen3-Coder-30B-A3B-Instruct`

Changes were limited to the relevant runtime configuration, SQL-generation entry point and pipeline integration.

The original general-purpose model context is restored after SQL generation, including when an exception occurs. Provider unavailability triggers recovery using the active general-purpose model. Corrective SQL and final analysis continue using the general-purpose model.

When `SQL_MODEL_NAME` is unset or empty, the original behaviour is preserved.

The offline benchmark continues calling `generate_sql()` directly with explicit model selection and fallback disabled. Production routing therefore does not contaminate subsequent model comparisons.

Regression tests were introduced for specialized routing, provider failure, context restoration, existing fallback preservation and disabled routing. Existing pipeline mock targets were updated.

### Local application validation

The analytical question concerned Egypt's population change between 2000 and 2023.

Five baseline requests and six routed requests were collected.

| Metric | Baseline | Routed | Reduction |
|---|---:|---:|---:|
| Mean SQL latency | 7.846 s | 1.131 s | 85.6% |
| Mean measured pipeline latency | 19.472 s | 11.730 s | 39.8% |
| SQL share of measured latency | 40.3% | 9.6% | — |

All six routed requests generated equivalent endpoint-selection, absolute-change and percentage-change SQL calculations.

Pipeline latency represents the sum of instrumented stages, not independently measured browser-to-browser latency.

### AWS preproduction validation

Six baseline requests and seven routed requests were collected using the preproduction Lambda environment.

| Metric | Baseline | Routed | Reduction |
|---|---:|---:|---:|
| Mean SQL latency | 5.329 s | 3.418 s | 35.9% |
| Median SQL latency | 5.228 s | 1.148 s | 78.0% |
| Mean Lambda duration | 17.296 s | 15.599 s | 9.8% |
| Median Lambda duration | 15.905 s | 13.191 s | 17.1% |
| Median warm Lambda duration | 15.510 s | 12.103 s | 22.0% |
| Maximum memory usage | 409 MB | 409 MB | Unchanged |

Five routed requests achieved SQL generation latencies between 1.099 and 1.163 seconds. Two additional requests experienced elevated latencies of 12.397 and 5.894 seconds.

These observations were retained in the aggregate statistics. The filtered logs do not establish whether the spikes were caused by provider congestion, retries or fallback activity.

A 10-second Lambda initialization timeout was observed following deployment. The execution environment subsequently initialized and completed the analytical request. Consequently, the first-request measurements are not directly comparable as controlled cold-start measurements.

### Production validation

Following the merge into `main`, SQL routing was deployed and activated in the production Lambda environment.

Eight analytical requests were captured in CloudWatch.

| Metric | Production |
|---|---:|
| Mean SQL generation latency | 1.091 s |
| Median SQL generation latency | 1.100 s |
| Minimum SQL generation latency | 0.965 s |
| Maximum SQL generation latency | 1.164 s |
| Mean Lambda invocation duration | 13.360 s |
| Median Lambda invocation duration | 13.300 s |
| Mean warm invocation duration | 13.135 s |
| Median warm invocation duration | 11.791 s |
| Maximum observed memory usage | 453 MB |
| Allocated memory | 1,024 MB |

All eight analytical requests logged selection of the specialized SQL model and completed the instrumented analysis loop.

Non-analytical application requests were excluded from the analytical latency statistics.

A matching pre-routing production baseline was not collected in the supplied logs. Therefore, no production-specific percentage improvement is claimed.

### Consolidated SQL generation results

| Environment | Statistic | General model | Specialized model | Reduction |
|---|---|---:|---:|---:|
| Extended offline benchmark | Mean | 6.738 s | 0.982 s | 85.4% |
| Local application | Mean | 7.846 s | 1.131 s | 85.6% |
| AWS preproduction | Mean | 5.329 s | 3.418 s | 35.9% |
| AWS preproduction | Median | 5.228 s | 1.148 s | 78.0% |
| AWS production | Mean | Not measured | 1.091 s | — |

### Final decision

Retain Qwen3-Coder-30B-A3B-Instruct as the specialized initial SQL-generation model.

The offline benchmark, local application measurements and AWS deployment measurements demonstrate that task-specific model selection can substantially reduce typical SQL generation latency.

The extended benchmark nevertheless recorded a six-percentage-point difference in provisional reviewed correctness between the general-purpose model and the specialized model. The deployment decision therefore represents a latency–correctness trade-off, not a claim of model equivalence.

The existing SQL guardrails, deterministic DuckDB execution and general-purpose analytical correction loop remain unchanged. These mechanisms do not guarantee detection of every semantically incorrect SQL statement.

Production timing logs confirm operational routing but do not independently establish numerical correctness for every analytical request.

### Rollback strategy

Disable specialized SQL routing by removing or clearing `SQL_MODEL_NAME` in the production Lambda environment.

The application will revert to the existing general-purpose model-selection and fallback architecture without requiring the routing implementation to be removed.

### Future work

Indicator discovery is now the largest measured production pipeline bottleneck.

Further work should investigate:

- Indicator discovery latency and caching opportunities.
- Hosted inference latency variability.
- Semantic correctness of complex analytical queries.
- Persistent per-attempt benchmark adjudication.
- Token usage and inference cost instrumentation.
- Lambda initialization performance.
- Centralized evaluation configuration.

These improvements are deferred to separate feature branches.

The model benchmarking and SQL routing implementation workstreams are closed. Further optimization should proceed independently.


## 2026-12-07 - SQL prompt optimization: percentage-point calculations

**Status:** Benchmark completed; prompt modification accepted for integration.

### Hypothesis

The extended SQL benchmark identified recurring confusion between percentage-point changes and relative percentage changes in Q21 and Q26.

The production SQL-generation prompt was extended to explicitly distinguish the two operations, including a numerical example. No model, execution guardrail or analytical architecture changes were introduced.

### Methodology

The original and modified prompts were evaluated using Qwen3-Coder-30B-A3B-Instruct on the same 50 benchmark questions, with three repetitions per question.

Source runs:

- Original: `benchmark_20261206_170942.jsonl`
- Modified: `benchmark_20261207_070615.jsonl`

Each experiment contains 150 Coder attempts. Frozen reference results, generation settings and execution restrictions were retained.

### Results

| Metric | Original | Modified |
|---|---:|---:|
| Automatically correct | 83 | 89 |
| Review required | 53 | 54 |
| Automatically incorrect | 7 | 4 |
| SQL execution failures | 7 | 3 |
| Reviewed correctness | 133/150 | 141/150 |
| Reviewed correctness rate | 88.67% | 94.00% |
| Execution success | 95.33% | 98.00% |
| Mean SQL latency | 0.982 s | 0.941 s |
| Median SQL latency | 0.918 s | 0.911 s |
| Q21/Q26 reviewed correctness | 2/6 | 5/6 |

Review accepts equivalent aliases and output layouts while requiring correct numerical results and preservation of analytical identities. Q41 results were verified by year and indicator identity, correcting the known comparator false negatives. Raw benchmark logs remain unchanged.

### Targeted failure analysis

The original prompt produced four instances of confusion between percentage-point differences and relative percentage changes across Q21 and Q26.

The modified prompt eliminated this specific error in the six targeted attempts.

The remaining Q26 failure reversed the subtraction order, returning −35.905443 rather than +35.905443 percentage points.

### Remaining limitations

- Q05: two attempts omitted country identifiers.
- Q26: one attempt reversed subtraction operands.
- Q44: three attempts incorrectly separated indicator-specific calculations.
- Q48: three attempts generated prohibited nested SELECT statements.

The observed reviewed correctness improvement was 5.33 percentage points. Execution success increased by 2.67 percentage points, with no observed latency penalty.

The experiment reused known benchmark questions, and generation remains stochastic. Therefore, the results demonstrate improvement on this benchmark rather than generalization to unseen questions or a causal improvement in every analytical category.

### Decision

Retain the percentage-point clarification in `generate_sql()`.

Restore the benchmark's original two-model configuration before merging the prompt change into `main`.

Other identified failure categories will be addressed through separate controlled experiments. Preserve the current SQL guardrails and model-routing architecture.
## 2026-12-22 - Decomposition model routing and prompt optimization

**Status:** Comparative benchmark completed; retain the general-purpose decomposition model. Revised prompt selected provisionally, pending latency comparison and scope-classification regression tests. No production deployment is implied.

### Methodology

The decomposition benchmark reuses the 50 questions and expected selections from `cases/sql_benchmark_cases_50.json`. Both `Qwen/Qwen3-235B-A22B-Instruct-2507` and `Qwen/Qwen3-Coder-30B-A3B-Instruct` were evaluated once per question with the original prompt and once with the revised prompt (200 observations across the two completed experiments). Model selection was scoped using `model_session()`, with fallback disabled.

The automated comparator uses order-independent sets of normalized measurement, ISO3 country, start-year and end-year tuples. Manual review distinguishes equivalent metric descriptions from missing qualifiers or genuine extraction errors. Set comparison does not detect duplicated identical requirements. This benchmark focuses on decomposition, not downstream indicator discovery or full scope-classification coverage.

The revised prompt strengthens explicit measurement qualifiers, separates analytical operations from measurements, distinguishes scope from reported-data availability and reinforces supported-request consistency. The benchmark was also extended to retain decomposition status and handle observed validation exceptions at question level. An interrupted revised-prompt run exposed a trailing Markdown fence causing JSON parsing failure; it is not included in the completed-run statistics.

### Results

| Metric | 235B original | 235B v2 | Coder original | Coder v2 |
| --- | ---: | ---: | ---: | ---: |
| Exact matches | 37/50 | 39/50 | 20/50 | 26/50 |
| Exact-match accuracy | 74% | 78% | 40% | 52% |
| Reviewed semantic accuracy (provisional) | 48/50 (96%) | 50/50 (100%) | 28/50 (56%) | Not adjudicated |
| Empty decompositions | 1 | 0 | 9 | Not reported |
| Mean decomposition latency (s) | 2.889 | Not reported | 0.899 | Not reported |
| Median decomposition latency (s) | 2.436 | Not reported | 0.833 | Not reported |

The original Coder experiment reduced mean decomposition latency by approximately 69% (3.21x speedup), but at a substantial observed reliability cost. Revised-prompt latency has not yet been compared; no claim of unchanged latency is made.

### Paired analysis

The same question IDs were paired across prompt versions for each model. Exact two-sided McNemar tests were calculated from the discordant pairs.

| Outcome | 235B | Coder |
| --- | ---: | ---: |
| Incorrect to correct | 2 | 10 |
| Correct to incorrect | 0 | 4 |
| Remained correct | 37 | 16 |
| Remained incorrect | 11 | 20 |
| Net accuracy change | +4 pp | +12 pp |
| Exact two-sided p-value | 0.5000 | 0.1796 |

Neither observed increase is statistically significant at the 5% threshold. The tests are exploratory: the prompt was revised using these same questions, some questions are related, and there was only one completed run per prompt/model configuration. Generalization and run-to-run reliability have not been established.

### Qualitative findings

- The original 235B model's 13 exact-match failures included 11 contextually equivalent metric descriptions, one loss of currency specificity (Q32), and one empty decomposition (Q47).
- Under v2, Q32 and Q47 became exact matches. The 11 remaining mismatches (Q10, Q11, Q12, Q17, Q21, Q24, Q26, Q29, Q31, Q40 and Q45) were judged equivalent in context; country, year boundaries and distinct requirement coverage matched the fixtures.
- The original Coder model's 30 exact-match failures included eight contextually equivalent mismatches, 12 currency omissions, one aggregation-related metric description and nine empty decompositions. Although v2 improved net exact-match accuracy, four previously correct outputs regressed. Full semantic adjudication of Coder v2 is not available.
- The provisional semantic assessments accept equivalent descriptions in context and do not establish correct downstream indicator selection. Q47 tests unavailable observations through 2030; the desired scope behavior must remain consistent with the application policy.

### Decision

Retain `Qwen/Qwen3-235B-A22B-Instruct-2507` for question decomposition. Do not introduce Coder routing for this stage on the current evidence. Preserve specialized Coder routing for initial SQL generation; this experiment does not change other stage-specific decisions.

Prefer prompt v2 for decomposition subject to comparing its latency against the original and passing existing scope-classification and regression tests. Record the final validation before release; do not interpret 100% reviewed semantic accuracy on the development benchmark as a general reliability guarantee. Stop further decomposition prompt optimization unless new evidence justifies it.

Keep original result files separately from revised results. The notebook records the exploratory analysis, and the benchmark supports structured outputs for future comparisons. Generated results remain outside Git; retain the raw files locally or in the experiment archive.

## 2026-12-24 - Additional decomposition model screening

**Status:** Screening closed; retain the 235B model for question decomposition.

### Objective

Investigate whether additional smaller general-purpose models can reduce decomposition latency or inference cost without compromising reliability. This extends the decomposition benchmark of 2026-12-22 and does not revisit the specialized SQL-routing decision.

### Qwen3-30B-A3B-Instruct-2507

The experiment with `Qwen/Qwen3-30B-A3B-Instruct-2507` was stopped before completing the 50-question benchmark. Eleven logged LLM request durations were available:

| Metric | Observed |
| --- | ---: |
| Requests timed | 11 |
| Mean request latency | 2.78 s |
| Minimum request latency | 2.28 s |
| Maximum request latency | 3.45 s |

These preliminary timings did not demonstrate a compelling latency advantage over the existing 235B decomposition model (historical mean decomposition latency of 2.889 s). The measurements are indicative rather than a controlled like-for-like comparison of complete decomposition timings.

The following Hugging Face inference-provider prices were recorded during the experiment (USD per million tokens):

| Model | Provider | Input | Output | Estimated cost per 1,000 decompositions |
| --- | --- | ---: | ---: | ---: |
| Qwen3-235B | DeepInfra | $0.09 | $0.55 | $0.2175 |
| Qwen3-235B | Parasail | $0.14 | $0.80 | $0.3300 |
| Qwen3-30B | Nebius | $0.10 | $0.30 | $0.1950 |

The estimates assume 1,500 input and 150 output tokens per question, without prompt caching. Relative to the cheapest 235B provider in this comparison, the estimated saving is approximately 10.3%. These are historical quoted rates and illustrative token assumptions, not measured billing or guarantees of future prices or provider availability.

Given the limited apparent latency advantage and marginal estimated cost saving against DeepInfra, completing the 30B experiment was not considered worthwhile. No full-benchmark accuracy or statistical equivalence claim is made for this model. It is distinct from the previously evaluated Qwen3-Coder-30B-A3B-Instruct model.

### Qwen3.5-9B

The subsequent experiment with `Qwen/Qwen3.5-9B` produced 45 empty requirement lists across the 50 benchmark questions.

| Metric | Result |
| --- | ---: |
| Questions evaluated | 50 |
| Empty decompositions | 45 (90%) |
| Non-empty decompositions | 5 (10%) |
| Maximum possible question-level correctness | 5/50 (10%) |

The upper bound assumes that all five non-empty decompositions were correct; their actual correctness was not established by this count. The empty-output count alone is sufficient to reject this configuration for the task. Further failure-mode investigation and prompt tuning were deliberately not pursued because they would not change the current model-selection decision.

### Decision

- Retain `Qwen/Qwen3-235B-A22B-Instruct-2507` for question decomposition, with the revised prompt decision and validation qualifications recorded on 2026-12-22.
- Do not introduce decomposition routing to either of the additional models under the evaluated configurations.
- Preserve the existing specialized SQL generation routing to Qwen3-Coder-30B-A3B-Instruct.
- Close the decomposition model-screening workstream unless new evidence or materially different cost, latency or reliability requirements justify reopening it.

No production code or configuration changes follow from these additional screening experiments.
