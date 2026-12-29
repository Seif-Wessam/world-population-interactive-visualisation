# World Population Explorer

**An AWS-hosted population dashboard with a publicly deployed, experimental World Bank analytics agent.**

Explore historical population observations on a rotatable globe, inspect economy-level time series, and browse the engineering work behind an end-to-end environmental/geospatial-style data application.
Ask the AI Data Analyst questions about World Bank statistical indicators. Inspect the answer alongside query results, generated SQL and selected indicator metadata.

**[Open the live dashboard and live assistant](https://kgywd5fzmf347xiiw2rlz73hm40eiyby.lambda-url.eu-north-1.on.aws/)** · 
**[Watch the demo](https://github.com/user-attachments/assets/b9c95f83-1d33-4023-b44e-0b4245502bc6)** · **[Engineering case study](https://seif-wessam.github.io/world-population-interactive-visualisation/world-population.html)** · **[Personal portfolio](https://seif-wessam.github.io/world-population-interactive-visualisation/)**

![World Population Explorer dashboard](docs/assets/world-population-explorer-screenshot.png)

> **Status (December 2026):** The population globe and AI Data Analyst are deployed on AWS. The analyst checks question scope, discovers World Bank Data360 indicators, retrieves observations and uses validated read-only SQL in DuckDB to support its answers. The application remains under active development; see the [agent README](agentic_framework/README.md) for capabilities and limitations.

## Project components

| Component | What it does | Maturity |
| --- | --- | --- |
| [Population ingestion](ingestion/README.md) | Retrieves World Bank population observations and metadata, validates pagination and record counts, and writes enriched JSON to S3 | Implemented and deployed; ingestion invoked manually |
| [Population dashboard](dash_app/README.md) | Serves an interactive Dash/Plotly globe and historical population details through AWS Lambda | Implemented and deployed |
| [Agentic analytics framework](agentic_framework/README.md) | Checks question scope, discovers World Bank Data360 indicators, retrieves data and generates answers supported by guarded SQL results | Publicly deployed; under active development |

## Dashboard features

- **Complete, checked ingestion:** Retrieves the World Bank `SP.POP.TOTL` indicator from 1970 onward, requests all API pages, and checks reported counts and pagination metadata.
- **Metadata enrichment:** Preserves economy identifiers, ISO3 map codes, region labels, and aggregate flags; missing values remain `null` rather than becoming zero.
- **Interactive globe:** Rotatable Plotly orthographic map, logarithmic Viridis color scaling, and selection of individual World Bank economies.
- **Linked analytical views:** Latest available population value and historical chart for the selected economy; clear-selection support and responsive interface.
- **Serverless delivery:** Python/Dash behind Gunicorn and AWS Lambda Web Adapter; population data loaded from S3 on the first data request and cached per process; the initial interface includes loading and retry feedback.
- **Engineering workflow:** Python tests, Docker images, GitHub Actions and Amazon ECR.

*The visualization represents World Bank economies, including some territories, not just sovereign states. Aggregate groups remain in source data but are excluded from individual-economy maps.*

## Architecture

### Deployed population application

```mermaid
flowchart TD
    WB[World Bank Indicators API] --> I[Ingestion Lambda]
    I --> S3[(S3 enriched JSON)]
    S3 -->|load on first data request| D[Dash / Flask + pandas]
    U[Browser] <-->|HTTPS| URL[Lambda Function URL]
    URL <--> A[Lambda Web Adapter]
    A <--> G[Gunicorn]
    G <--> D
```

- **Ingestion:** A separate container-based Lambda collects and enriches population data and writes to S3. Updating the ingestion Lambda image does **not** run ingestion; invocation is a separate step.
- **Serving:** A container-based dashboard Lambda receives HTTP traffic through its Function URL, translated by Lambda Web Adapter to Gunicorn/Dash. The dashboard does not query the World Bank on every click.
- **Caching limitation:** An already warm dashboard process may retain an older DataFrame after S3 is refreshed. Scheduled ingestion and automatic in-process refresh are not yet implemented.

### AI Data Analyst

```mermaid
flowchart TD
    Q[Natural-language question] --> L[Hosted Qwen]
    L -->|MCP search| M[World Bank Data360 MCP]
    M --> S[Validated indicator selection]
    S --> R[Paginated observations + metadata]
    R --> N[Python normalization]
    N --> DB[(In-memory DuckDB)]
    L -->|SQL from schema| V[SQLGlot validation]
    V --> DB
    DB --> O[Evidence + bounded follow-up SQL]
    O --> F[Model-written answer + available results]
    R -.-> P[(Optional S3 raw / Parquet writes)]
    N -.-> P
```

The AI Data Analyst is integrated into the deployed Dash application. Questions are classified as supported, partially supported, requiring clarification or outside scope before indicator discovery begins.

For partially supported requests, only the extracted analytical question is passed to subsequent model stages. Python validates the structured requirements and indicator selections. Retrieved annual observations are normalized and loaded into DuckDB, where validated read-only SQL produces evidence for the final answer.

The interface displays the answered portion of mixed requests alongside the answer, available query results, SQL and indicator metadata. The table and SQL preserve the first successful query; follow-up queries may also inform the answer. Model classification and interpretation can still make mistakes, and prose claims are not individually validated against the results. The GUI disables agent S3 writes; optional persistence is available through direct backend use. S3 cache lookup and freshness reuse are not implemented. See [implementation details](agentic_framework/README.md) and [architecture decisions](agentic_framework/docs/DECISIONS.md).

## Technology and repository structure

| Area | Main tools | Path |
| --- | --- | --- |
| API ingestion | Python, World Bank API, boto3, AWS Lambda | [`ingestion/`](ingestion/) |
| Interactive visualization | Dash, Plotly, pandas, CSS | [`dash_app/`](dash_app/) |
| Cloud delivery | Docker, Gunicorn, Lambda Web Adapter, ECR, S3 | [`dash_app/Dockerfile`](dash_app/Dockerfile), [`ingestion/Dockerfile`](ingestion/Dockerfile) |
| CI / deployments | pytest, GitHub Actions, AWS OIDC | [`.github/workflows/`](.github/workflows/) |
| Agentic analytics | Qwen, OpenAI SDK via Hugging Face router, MCP, DuckDB, SQLGlot, pandas, Parquet/S3 | [`agentic_framework/`](agentic_framework/) |

The project illustrates georeferenced **country-level visualization**, not advanced spatial analysis such as raster transformations or spatial joins.

## Status and deployment boundaries

| Capability | Status |
| --- | --- |
| World Bank population ingestion, enrichment, pagination checks | Implemented |
| S3 population dataset and dashboard Lambda / Function URL | Deployed in AWS |
| Interactive globe, selection and time-series chart | Implemented and browser-tested |
| GitHub Actions tests and container-image publishing | Implemented |
| Ingestion workflow updates ingestion Lambda image | Implemented; manually triggered |
| Dashboard workflow updates dashboard Lambda image | **Not implemented**; update remains manual after ECR push |
| Scheduled population ingestion / warm-process refresh | Not implemented |
| World Bank Data360 agent: discovery, retrieval, normalization, guarded SQL | Implemented and deployed |
| Agent UI in Dash | Publicly deployed |
| Natural-language answers supported by SQL results | Implemented |
| Question scope classification and partial-request isolation | Implemented; classification errors remain possible |
| Public agent deployment | Deployed on AWS Lambda |

## Getting started

### Run the population dashboard locally

Use Python 3.13. From the repository root:

```powershell
python -m pip install -r requirements-dev.txt
# Configure local AWS credentials with S3 read access to the population object
python -m dash_app.app
```

Open `http://127.0.0.1:8050`. The local entry point uses the Dash development server; the deployed image uses Gunicorn. By default, the dashboard reads `s3://webgis-population-app/data/enriched_population_data.json` on the first data request. The AI tab is disabled locally by default; see [AI configuration](dash_app/README.md#local-configuration) to enable it. See [dashboard setup](dash_app/README.md) and [ingestion instructions](ingestion/README.md).

### Run tests

```powershell
python -m pytest -q
# or dashboard-only:
python -m pytest dash_app/tests -q
```

These tests validate application and ingestion logic; they do not replace browser-based checks for globe rotation or responsive behavior. Agent live tests additionally require network access, model credentials, and sometimes AWS credentials; see the [agent README](agentic_framework/README.md).

### Build and deploy

- [Ingestion deployment](.github/workflows/deploy_ingestion.yml): manually initiated; runs CI, builds and pushes an ECR image, **updates ingestion Lambda**. Then separately invoke ingestion to refresh S3.
- [Dashboard image build](.github/workflows/deploy_dashapp.yml): manually initiated; runs CI, builds and pushes the dashboard container image to ECR. **Does not update the dashboard Lambda code**. Follow [dashboard deployment instructions](dash_app/README.md) for the manual image update.

AWS charges may be incurred by the public endpoint; budgets and alerts are not hard usage limits.

## Known limitations and next steps

- No scheduled ingestion, automatic S3 freshness metadata, or cache invalidation for warm dashboard processes.
- No comprehensive content-level data-quality validation beyond the existing ingestion checks.
- The Plotly globe can exhibit a rendering issue under extreme vertical rotation.
- Some deployment settings remain hard-coded; the dashboard Lambda image update is manual.
- AI submissions run synchronously. Authentication, per-user quotas and a global token budget are not implemented in the application code.
- Scope classification can misinterpret mixed requests or omit an underspecified analytical part instead of requesting clarification.
- Some disaggregated indicators, including sex-specific population series, are not yet supported by normalization.
- Model-generated answers require verification against the displayed results, SQL and metadata.

Near-term priorities: improve mixed-request handling, support validated sex disaggregation, strengthen usage controls, and add S3 caching.

## Data source and attribution

Population data: [World Bank — Population, total (`SP.POP.TOTL`)](https://data.worldbank.org/indicator/SP.POP.TOTL). Source API: [World Bank Indicators API](https://datahelpdesk.worldbank.org/knowledgebase/topics/125589-developer-information). Agent source: [World Bank Data360 MCP](https://worldbank.github.io/data360-mcp/). The two World Bank interfaces may expose different datasets, definitions, or revisions; their observations should not be treated as automatically identical.

For more on engineering trade-offs, see [Architecture Decision Log](agentic_framework/docs/DECISIONS.md).
