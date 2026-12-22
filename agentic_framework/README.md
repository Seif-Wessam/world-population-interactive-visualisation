# World Bank Agentic Analytics Framework

A Python backend for model-assisted analysis of World Bank Data360 indicators, integrated into the publicly deployed Dash AI Data Analyst.

**Status (December 2026): Deployed on AWS Lambda and under active development.**
The code implements hosted Qwen inference, multi-indicator MCP discovery, paginated retrieval, normalization, guarded DuckDB SQL, optional S3 persistence, and evaluation scripts. The [live Dash AI Data Analyst](https://kgywd5fzmf347xiiw2rlz73hm40eiyby.lambda-url.eu-north-1.on.aws/) invokes this backend. The public GUI requires agent S3 writes to be disabled; optional persistence remains available through direct backend use.

The central design choice is to **let the model interpret and propose, while Python validates and executes**. DuckDB calculates query results from retrieved source data. The model writes the final explanation using those results, but individual prose claims are not programmatically checked and can still be wrong.

## 1. What works today

| Stage | Implementation | Status |
| --- | --- | --- |
| Hosted model | `llm_client.py` delegates to `model_runtime.py`: OpenAI SDK via Hugging Face router, configurable Qwen model, bounded retries and optional per-question fallback | Implemented; requires `HF_TOKEN` |
| Scope classification | `llm_client.py` validates structured requirements and supported/partial/clarification/out-of-scope decisions | Implemented; model errors remain possible |
| Indicator discovery | `discovery.py` discovers each indicator from validated requirements through Data360 MCP; returned IDs and scope are validated | Implemented; multi-indicator path live-tested |
| Source retrieval | `mcp_client.py` allowlists Data360 tools and paginates observation retrieval; `main.py` retrieves metadata separately for each selection | Implemented for selected annual datasets |
| Normalization | `transform.py` validates annual data, units, identifiers, disaggregation assumptions and duplicates | Implemented for supported schemas |
| SQL generation | `main.py` prompts the model with the live DuckDB schema and selection | Implemented |
| SQL restrictions | `sql_guard.py` parses SQL with SQLGlot; `analytics.py` limits the schema and executes in in-memory DuckDB | Implemented with restricted SQL subset |
| Persistence | `main.py` optionally writes raw response/metadata JSON and normalized Parquet to S3 | Implemented as writes, **not cache reads** |
| Tests / evaluation | Unit and integration tests plus reference-SQL, MCP-versus-S3 and text-to-SQL evaluation scripts | Implemented as scripts/tests; results vary with live services |
| Durable cache catalog and freshness policy | Empty `cache.py` placeholder | **Not implemented** |
| Analysis controller | `controller.py` registers executed SQL evidence, permits bounded follow-up queries and returns complete/partial/failed outcomes | Implemented |
| Dash GUI and narrative answer | `dash_app/agent/` displays model-written answers, first successful query results, SQL and selected indicator metadata | Publicly deployed; experimental |
| Shared configuration and durable audit modules | `config.py` and `audit.py` remain empty | **Not implemented** |
| Authentication, per-user quotas and background execution | No implementation in the current application | **Not implemented** |

Do not equate an existing module or test file with a production-ready implementation. In particular, live correctness and inference reliability are still being evaluated.

## 2. Current supported workflow

```mermaid
flowchart TD
    U[Question] --> Q[Classify scope and validate requirements]
    Q -->|Clarification or outside scope| STOP[Return scope message]
    Q -->|Supported analytical portion| D[Discover and validate each indicator via Data360 MCP]
    D --> R[Fetch pages and metadata independently]
    R --> T[Normalize and validate each dataset]
    R -.-> P[(Optional S3 raw and Parquet writes)]
    T -.-> P
    T --> C[Concatenate long-form observations and indicators metadata]
    C --> B[(In-memory DuckDB)]
    B --> SC[Inspect allowed schema]
    SC --> G[Qwen: generate SQL]
    G --> V[SQLGlot guard]
    V --> E[DuckDB execution]
    E --> O[Register executed SQL evidence]
    O --> A{Model action}
    A -->|Follow-up SQL within limits| V
    A -->|Answer| UI[Deployed Dash answer and results UI]
```

`answer_question(question)` in `main.py` is the orchestration entry point. It:

1. Classifies scope and validates measurement requirements. Clarification and out-of-scope decisions stop before discovery; partial requests pass only their extracted analytical portion to later model stages. Qwen then iteratively discovers each indicator. Final indicator/database identifiers must originate from observed MCP search results, and selected scope is checked.
2. Retrieves each selected indicator's paginated observations and metadata independently.
3. Optionally persists each raw payload and normalized Parquet dataset to S3 before/after transformation.
4. Normalizes and validates per-indicator annual observations, then combines them into a shared long-form `observations` table and a separate `indicators` metadata table.
5. Asks Qwen for SQL over the actual DuckDB schema. For basic multi-indicator series, conditional aggregation can align indicators without self-joining observations.
6. Uses `sql_guard.py` to validate generated SQL and executes it in DuckDB. `controller.py` registers successful results as evidence, lets the model request bounded follow-up SQL or return an answer, and preserves available results if analysis cannot finish.
7. Returns the answer and analysis status alongside the first successful DataFrame/SQL, selections, metadata and scope decision. The UI does not yet expose the full follow-up query history.

**Scope:** One or multiple indicators and countries for compatible annual observations; each discovered selection has one country and year range. The documented live multi-indicator evaluation covers two indicators and one country. CTEs, subqueries, windows and observation self-joins remain unsupported. Selected date ranges are not proof of complete annual coverage. Valid SQL does not establish semantic correctness. **The model synthesizes a natural-language answer from SQL evidence; a completed analysis is not a guarantee of factual or semantic correctness.** The SQL guard is defense in depth, not a full security sandbox.

## 3. Design choices

- **World Bank Data360 MCP instead of invented indicator identifiers:** the model must search the live tool and select an observed indicator/database pair.
- **Bounded tool access:** Python exposes specific MCP tools, not unrestricted model execution; the discovery loop has a fixed turn limit and observation pagination has a page cap.
- **Bounded analysis:** up to five SQL attempts (including rejected queries), four ordinary analysis turns and one final answer-only turn by default. Evidence rows are included only when the full result fits 200 rows and 16,000 UTF-8 bytes; otherwise rows are withheld and the model is asked for a smaller query. Total analysis state is capped at 48,000 bytes. DuckDB has a 256 MB memory limit and results above 1,000 rows are rejected.
- **Raw-first persistence:** retain source payloads so transformations can later be audited. Current S3 keys under `agent_cache/prototype/` are predictable and can be overwritten by another run with the same selection; immutable versioning is **not** in place.
- **DuckDB over an always-on database server:** suitable for local analytical computation over limited data volumes.
- **SQLGlot validation + restricted DuckDB connection:** validates table/column usage and supported SQL constructs and disables external access in the DuckDB connection.
- **Shared long-form multi-indicator table:** normalize independently, then concatenate observations and use conditional aggregation for basic annual comparisons; advanced join/window/CTE capabilities are deferred until the SQL guard is extended and tested.
- **Separate evaluations:** fixed-S3-population text-to-SQL benchmarks and live Data360 comparisons test different failure modes; their sources and versions are not interchangeable.

Detailed trade-offs and proposed follow-ups: [Architecture Decision Log](docs/DECISIONS.md).

## 4. Repository map

| Path | Purpose |
| --- | --- |
| `main.py` | Orchestration, independent retrieval, normalization, S3 writes, combined DuckDB analysis |
| `discovery.py` | Multi-requirement indicator search, selection validation and deduplication |
| `llm_client.py` | Scope classification, SQL generation and analysis-action prompts |
| `model_runtime.py` | Lazy model client, bounded HTTP retries and optional per-question fallback |
| `controller.py` | Evidence registry, bounded SQL/answer loop and partial-result handling |
| `mcp_client.py` | Allowlisted MCP calls and pagination-aware observation retrieval |
| `transform.py` | Normalize and validate observations/metadata |
| `analytics.py` | Create in-memory DuckDB tables, inspect schema, execute guarded queries |
| `sql_guard.py` | Parse/restrict generated SQL using SQLGlot |
| `evaluation/` | Reference-query benchmarks, S3 comparisons, MCP/SQL experiments |
| `tests/` | Unit and integration tests; live tests may depend on external services |
| `docs/DECISIONS.md` | Engineering decisions and trade-offs |
| `cache.py`, `audit.py`, `config.py` | Reserved empty modules; future refactoring targets |

## 5. Local setup

Use Python 3.13 and a virtual environment, from the repository root:

```powershell
python -m pip install -r agentic_framework/requirements.txt
```

Configure the model credentials in an ignored `agentic_framework/.env` (see `.env.example`) or your process environment. `model_runtime.py` reads `HF_TOKEN`, uses `MODEL_NAME` (default `Qwen/Qwen3.5-9B`) and calls `https://router.huggingface.co/v1` through the OpenAI SDK. `FALLBACK_MODEL_NAME` optionally selects a fallback after retryable HTTP errors; a successful fallback is retained for the remaining calls in that question. Connection failures and timeouts stop the request; authentication, billing and invalid-request errors are not retried. **Check your account's availability, pricing and quota.** Do not commit real credentials.

To test MCP connectivity only:

```powershell
python -m agentic_framework.mcp_client
```

To run the integrated prototype without writing to S3:

```powershell
$env:AGENT_SKIP_S3 = "1"
python -m agentic_framework.main
```

To enable prototype writes to S3, unset `AGENT_SKIP_S3` or set it to `0`; configure AWS credentials with appropriate `s3:PutObject` permissions and optionally `AGENT_S3_BUCKET` and `AWS_REGION`. **These writes may replace objects at matching deterministic keys.** Use a development bucket for experiments. The agent requires connectivity to the Data360 MCP endpoint and the model provider.

To use the analyst through Dash, follow the [GUI setup](../dash_app/README.md#local-configuration). Set `ENABLE_AI_ANALYST=1`, `AGENT_UI_LIVE=1` and `AGENT_SKIP_S3=1`, with `HF_TOKEN` configured. Lambda environment variables must be configured separately; local `.env` files are not copied into the image.

Run unit tests:

```powershell
python -m pytest agentic_framework/tests -q
```

Some integration tests and `evaluation/` scripts require live MCP/inference access and may incur usage costs. They are not prerequisites for a local-only unit test run.

## 6. Evaluation: what counts as a correct answer?

A SQL query being syntactically valid is not enough. Tests and experiments cover multiple layers:

1. **Selection and retrieval:** Did the model choose an actual Data360 indicator with the right meaning and units? Were all response pages retrieved and the intended country/year scope respected?
2. **Schema and SQL safety:** Was the query restricted to approved tables and supported read-only syntax?
3. **Numerical/semantic correctness:** Do results match independently specified reference calculations, including filters, missing values, sorting and aggregations?
4. **Source comparability:** Where S3 population observations are compared with live MCP results, do definitions, indicator IDs, coverage, revisions and dimensions align?

Available scripts include `evaluation/sql/text_to_sql_benchmark.py`, `evaluation/integration/live_mcp_vs_s3.py` and `evaluation/integration/evaluate_multi_indicator.py`. A live two-indicator Egypt population/life-expectancy run for 2000–2023 passed a numerical comparison against independently retrieved MCP data (24 annual result rows). This is a single observed run, **not** a guaranteed accuracy level.

## 7. Limitations and safety boundaries

- Multi-indicator questions are supported for compatible annual series, but only basic two-indicator comparisons have been live-verified; advanced SQL and disaggregated dimensions remain restricted. Unsupported disaggregations or unit multipliers are intentionally rejected.
- S3 persistence is **write-only in the current request path**; there is no lookup, freshness tracking, reuse or immutable snapshot catalog.
- `controller.py` implements request-local evidence and analysis control; `cache.py`, `audit.py` and `config.py` remain empty, and durable provenance/audit storage is not implemented.
- The deployed experimental UI shows the first successful query and its SQL, while the answer can use follow-up queries that are not displayed. Individual prose claims and numeric references are not validated against evidence cells.
- SQLGlot checks do not replace runtime isolation, permissions, resource limits, semantic verification or security review.
- External inference and MCP availability, source revisions, token costs and errors can affect live experiments.
- Public deployment remains experimental. The synchronous Dash callback has no application authentication, per-user quotas, global token budget or background worker. Per-call model timeouts and bounded retry/analysis loops do not impose an overall request deadline; long requests can exceed serving timeouts.

## 8. Roadmap

- [x] Build MCP client, allowlist tools, and paginate supported observations.
- [x] Implement model-assisted indicator discovery tied to actual search results.
- [x] Normalize supported annual observations and metadata.
- [x] Implement in-memory DuckDB schema inspection, guarded SQL generation and execution.
- [x] Add optional raw JSON and normalized Parquet writes to S3.
- [x] Add initial unit/integration tests and evaluation scripts.
- [ ] Introduce immutable snapshot identifiers, cache catalog, and cache-hit/freshness behavior.
- [x] Add a reusable analysis controller and model runtime.
- [ ] Implement shared configuration and durable audit modules.
- [ ] Add structured provenance records, reproducible evaluation outputs and stronger failure/cost limits.
- [x] Support independently discovered multiple indicators with a shared long-form analytical schema; live-verify a two-indicator annual comparison.
- [ ] Broaden multi-country evaluation and support additional dimensions, complex joins and analytical SQL.
- [x] Deploy the Dash AI Data Analyst with scope handling and model-written answers from SQL evidence.
- [ ] Expose all follow-up query evidence and validate answer claims.
- [ ] Add background execution, authentication, quotas and an overall request budget.

## Sources and related documentation

- [World Population Explorer](../README.md) — deployed population dashboard and AI Data Analyst
- [Architecture Decision Log](docs/DECISIONS.md)
- [World Bank Data360 MCP](https://worldbank.github.io/data360-mcp/)
- [Model Context Protocol](https://modelcontextprotocol.io/)
- [DuckDB](https://duckdb.org/docs/) · [SQLGlot](https://github.com/tobymao/sqlglot)

