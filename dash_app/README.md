# 🌍 Population Dashboard and AI Data Analyst

An AWS-hosted Dash application combining an interactive World Bank population globe with an AI analyst for statistical questions.

**Deployment status (December 2026):** Both interfaces are publicly deployed on AWS Lambda. The application remains under active development.


## 🚀 Live application

[Open the application](https://kgywd5fzmf347xiiw2rlz73hm40eiyby.lambda-url.eu-north-1.on.aws/)

Explore historical population trends on the globe, or use the AI Data Analyst to ask questions about World Bank Data360 indicators. The analyst presents a natural-language answer, available query results, generated SQL and selected indicator metadata.

### Demo

[Recorded demonstration](https://github.com/user-attachments/assets/b9c95f83-1d33-4023-b44e-0b4245502bc6) · [Project portfolio](https://seif-wessam.github.io/world-population-interactive-visualisation/)

## Features

- Interactive orthographic globe with a logarithmic Viridis population colour scale.
- Latest year selected dynamically according to geographic coverage.
- Hover information showing original population values and observation years.
- Individual economies, including territories; aggregate groups are excluded.
- Country details panel showing the latest available population and historical time series.
- Clear and reselect functionality without replacing the globe during country selection.
- Responsive desktop and mobile layouts.
- Progressive initialization: the GUI can be served before population data is retrieved.
- Loading feedback, visible retrieval errors and a retry mechanism.
- Process-local caching to avoid repeated S3 downloads on cache hits.

## Architecture

The application separates ingestion, persistence, application initialization, data retrieval and visualization. The ingestion and dashboard Lambdas are independent AWS functions.

```mermaid
flowchart TD
    API[World Bank API] --> ING[Ingestion Lambda]
    ING --> S3[(Amazon S3)]
    GH[GitHub repository] --> CI[GitHub Actions]
    CI -->|Build and publish| ECR[(Amazon ECR)]
    ECR -->|Container image| LF[Dashboard Lambda]
    USER[Browser] <-->|HTTPS| URL[Lambda Function URL]
    URL <--> LF
    LF <--> LWA[Lambda Web Adapter]
    LWA <--> GUN[Gunicorn]
    GUN <--> DASH[Dash / Flask]
    DASH --> CACHE[Process-local population cache]
    CACHE <-->|S3 retrieval on cache miss| S3
```

### Data pipeline

1. The ingestion Lambda retrieves World Bank population observations.
2. Records are enriched using country metadata.
3. The resulting JSON dataset is persisted in S3.
4. The dashboard retrieves the dataset on demand, rather than during application initialization.
5. pandas prepares the data for visualization and country-level filtering.

The ingestion pipeline and S3 storage format are unchanged by the GUI performance refactoring. See the [ingestion guide](../ingestion/README.md) for implementation details.

### Application startup and GUI workflow

Previously, the application loaded the full population dataset and constructed the populated globe before Gunicorn could serve the Dash application. The revised architecture removes these operations from the application startup path.

```mermaid
flowchart TD
    A[Start Python application] --> B[Import essential dependencies]
    B --> C[Construct Dash layout and register callbacks]
    C --> D[Serve initial interface with empty globe]
    D --> E[One-time interval triggers globe callback]
    E --> L[Show loading feedback]
    L --> F{Population data cached?}
    F -->|Yes| H[Reuse prepared DataFrame]
    F -->|No| G[Retrieve JSON from S3 and prepare DataFrame]
    G -->|Success| I[Cache prepared DataFrame]
    I --> H
    G -->|Retrieval failure| J[Log exception and show error panel]
    J -->|User clicks Retry| L
    H --> K[Select latest eligible year and construct globe]
    K --> M[Return populated globe and year badge]
    M --> N[User explores countries]
```

The initial layout contains an empty globe, a year placeholder, the country details panel and the controls required for loading and recovery. The `dcc.Interval` component triggers the initial retrieval once per mount. The same initialization callback handles explicit retries.

This design reduces the critical path to server readiness. It does not eliminate Lambda cold starts, and the browser still needs to download and execute Dash and Plotly.js assets. The populated globe remains dependent on successful data retrieval and rendering.

### Lazy imports

Where possible, data-processing dependencies are imported inside the functions that require them rather than at module level. This defers unnecessary dependency initialization until population retrieval or visualization is requested.

Python reuses imported modules through `sys.modules`; the full import cost is normally incurred only once per process. Lazy imports defer work rather than eliminate it.

## Data handling and caching

The population dataset is retrieved from:

```text
s3://webgis-population-app/data/enriched_population_data.json
```

The data layer exposes `get_population_data()`, which initializes the S3 client, retrieves the JSON dataset, constructs a pandas DataFrame and normalizes observation years on the first successful call.

### Process-local cache

`functools.lru_cache(maxsize=1)` retains the prepared population DataFrame in memory. Subsequent callbacks in the same Python process can reuse it without downloading the dataset again.

- A cache miss triggers retrieval and preparation.
- A cache hit returns the existing prepared DataFrame.
- Exceptions are not cached, so a failed retrieval can be retried.
- Separate Lambda execution environments and worker processes do not share the cache.
- Concurrent initial cache misses may cause duplicate retrievals.
- Updating the S3 object does not automatically invalidate an existing cache.

New execution environments retrieve the latest available dataset on their first data request. Warm environments may continue serving an earlier snapshot. A cache-refresh strategy remains a planned improvement.

### Map preparation

`prepare_map_data()` selects individual economies with non-null population observations and non-empty ISO3 codes. ISO3 codes are normalized for map use. The latest observation year with valid data for more than 200 distinct economies is selected dynamically.

The map uses a base-10 logarithmic population transformation for colour mapping. Hover information retains the original population values. Missing observations are not replaced with zero.

### Historical population data

When a country is selected, the callback obtains the prepared population dataset through the same cached retrieval function, filters the selected economy and orders its observations chronologically.

The latest available observation for a particular economy can differ from the map year. Both are labelled independently. Unknown economies or unavailable histories are handled with an appropriate message.

## Client-side and server-side processing

Plotly.js handles browser-side rendering, globe rotation and hover interactions. These interactions do not normally require Python callbacks.

Initial globe population, retries, country selection and selection clearing use server-side Dash callbacks. A request travels through the Lambda Function URL, Lambda Web Adapter and Gunicorn to the Dash/Flask application. Dash returns the updated component properties to the browser.

Country selection updates the details panel without replacing the globe figure. Stable `uirevision` helps preserve interaction state across figure updates. Clearing a selection resets the details panel and `clickData`, allowing the same country to be selected again.

## Loading, error handling and recovery

The GUI explicitly represents the lifecycle of population retrieval:

| State | Interface behaviour |
| --- | --- |
| Initial | Empty globe and map-year placeholder |
| Loading | Loading indicator and retrieval status |
| Success | Populated globe, updated map year and hidden error panel |
| Failure | Existing globe preserved; visible error message and retry control |
| Retry | Retrieval attempted again; retry control temporarily disabled |

`dcc.Loading` provides component-specific loading feedback. The callback's `running` argument controls transient properties such as the retry button's disabled state, its label and the retrieval status message. Ordinary callback return values are delivered after execution completes.

S3 retrieval failures are translated into `PopulationDataLoadError`, preserving the original exception through exception chaining. Callbacks handle expected retrieval failures, log technical details and return safe user-facing feedback rather than allowing an unhandled exception to crash the request.

The country-history callback also handles retrieval failures because it may execute in a different Lambda environment with an empty cache.

A successful retry hides the error panel and populates the globe. Unexpected programming errors and data-validation or visualization failures require separate handling; the current retrieval exception handler is not a universal error handler.

## Performance engineering

### Methodology

The application was instrumented using `time.perf_counter()` to measure dependency imports, S3 client initialization, request overhead, payload transfer, JSON deserialization, DataFrame construction, data preparation and globe construction.

Python's import profiler was used to investigate the dependency tree:

```powershell
python -X importtime -m dash_app.app 2> import_profile.txt
```

Minimal Dash applications were benchmarked independently to establish a framework baseline. Each minimal configuration was executed three times and the median recorded.

### Original initialization breakdown

| Operation | First local measurement |
| --- | ---: |
| Python imports | 3.747 s |
| S3 client initialization | 0.214 s |
| S3 request | 0.795 s |
| S3 payload download | 1.070 s |
| JSON deserialization | 0.040 s |
| DataFrame construction | 0.039 s |
| Data preparation | 0.012 s |
| Populated globe construction | 0.882 s |
| Remaining initialization | 1.164 s |
| **Total initialization** | **7.963 s** |

The JSON payload was 2,532,761 bytes (approximately 2.53 MB). Imports, network retrieval and globe construction were more significant than JSON parsing and DataFrame preparation.

Selected cumulative import timings from a separate profiling run were approximately 1.510 s for Dash, 0.646 s for pandas and 0.509 s for Boto3. Cumulative import timings can overlap and should not be added together indiscriminately.

### Optimization decisions

- Defer unnecessary imports until the relevant functionality is invoked.
- Remove S3 retrieval and populated globe construction from module-level initialization.
- Construct the initial interface without population data.
- Trigger retrieval through a browser-initiated callback.
- Cache successful data retrieval within the Python process.
- Preserve the existing ingestion pipeline and complete historical dataset.

A separate latest-year S3 snapshot was considered but deferred: local transformation costs were small, and the potential network savings have not yet been measured in the deployed AWS environment.

### Local benchmark results

| Configuration | Initialization time |
| --- | ---: |
| Minimal Dash application (median of three runs) | 2.053 s |
| Minimal Dash with empty figure (median of three runs) | 2.114 s |
| Original application — run 1 | 7.963 s |
| Original application — run 2 | 6.209 s |
| Refactored application — run 1 | 3.499 s |
| Refactored application — run 2 | 3.313 s |
| Refactored application — run 3 | 3.122 s |

The observed refactored initialization times were approximately 3.1–3.5 seconds, compared with 6.2–8.0 seconds originally. The fastest observed refactored run was approximately 61% shorter than the first original run.

**Measurement scope:** These are local Python initialization measurements, not controlled end-to-end browser benchmarks or deployed Lambda cold-start results. The original two runs occurred with the development reloader enabled; subsequent runs used debug mode off. The deferred population callback must still execute before the globe is populated. Repeat controlled measurements and deployed cold/warm measurements are needed to quantify production performance.

### Resilience observation

During local testing, expired AWS credentials caused population retrieval to fail. After decoupling, the HTML, layout and callback dependencies were served successfully despite the retrieval failure. Once the expected exception was handled, the globe callback returned HTTP 200 instead of an unhandled HTTP 500. This demonstrates improved startup fault isolation; browser-level loading, error visibility and recovery should also be verified.

## Technology stack

| Component | Technology |
| --- | --- |
| Language | Python 3.13 |
| Data processing | pandas, NumPy |
| Dashboard | Dash / Flask |
| Visualization | Plotly / Plotly.js |
| Cache | functools.lru_cache |
| Cloud storage | Amazon S3 |
| Production web server | Gunicorn |
| Containerization | Docker |
| Container registry | Amazon ECR |
| Serverless hosting | AWS Lambda |
| HTTP integration | AWS Lambda Web Adapter |
| CI and image publishing | GitHub Actions |
| Cloud authentication | GitHub OIDC and AWS IAM |
| Testing | pytest |
| Monitoring | Amazon CloudWatch |

## Repository structure

| Path | Responsibility |
| --- | --- |
| `app.py` | Independent Dash initialization, layout assembly and callback registration |
| `data.py` | Lazy S3 retrieval, caching, year normalization, map preparation and country filtering |
| `layout.py` | Initial GUI, loading indicators, status messages and retry/error controls |
| `ui.py` | Empty globe, populated globe and historical chart specifications |
| `callbacks.py` | Deferred globe initialization, retry, country selection and retrieval error handling |
| `agent/agent_layout.py` | AI Data Analyst interface |
| `agent/agent_callbacks.py` | Agent callback and backend adapter |
| `agent/tests/` | Offline agent GUI tests |
| `assets/style.css` | Dashboard styling and responsive layouts |
| `assets/agent_style.css` | Agent styling |
| `requirements.txt` | Dashboard dependencies |
| `Dockerfile` | Production container configuration |
| `tests/` | Dashboard unit and regression tests |
| `eda/` | Exploratory analysis notebook |

The image publishing workflow is located at `.github/workflows/deploy_dashapp.yml`.

## Running locally

Use Python 3.13. From the repository root:

```powershell
python -m pip install -r requirements-dev.txt -r dash_app/requirements.txt
```

Configure AWS credentials with permission to read the S3 dataset. If using a named profile:

```powershell
$env:AWS_PROFILE = "your-profile-name"
```

Verify the active AWS identity:

```powershell
aws sts get-caller-identity
```

If your AWS login session has expired, reauthenticate using the command appropriate to your credential configuration (for example, `aws login` for the login-based profile used during development).

Start the application:

```powershell
python -m dash_app.app
```

Open `http://127.0.0.1:8050/`.

The local entry point uses the Dash development server with debug mode disabled for startup measurements. Production uses Gunicorn. The GUI can initialize without valid S3 credentials, but successful population retrieval requires authorized access.

## Testing

Run the dashboard tests from the repository root:

```powershell
python -m pytest dash_app/tests -q
```

Run the complete repository test suite:

```powershell
python -m pytest -q
```

The dashboard test strategy covers:

- Successful and failed S3 reads, year conversion and economy filtering.
- Chronological historical observations and missing values.
- Globe construction, logarithmic population values and Viridis colour scale.
- Empty globe and independent layout initialization.
- Callback registration without data retrieval.
- Successful globe initialization, retrieval failure and retry outcomes.
- Cache reuse and failure behaviour.
- Country selection, clearing and repeated selection.
- Initial visibility and presence of error, status and loading components.

Tests use mocked data retrieval where appropriate to avoid depending on AWS availability. Tests that previously passed a DataFrame into callback registration are adapted to the lazy retrieval interface; callback selection should use its output identity rather than registration order.

### Browser and deployment checks

Python unit tests cannot establish actual browser rendering or transient loading states. Before release, verify:

1. GUI appears independently of successful S3 retrieval.
2. Loading status and spinner appear during a sufficiently slow request.
3. Failed retrieval displays an error and allows retry.
4. Retry is temporarily disabled while retrieval runs.
5. Successful retry populates the globe and hides the error.
6. Rotation, country selection, history chart and clearing work correctly.
7. Responsive layout remains usable.
8. The public Lambda URL serves the intended image and feature flags; check inference usage and timeout behaviour separately.

## AI Data Analyst

The AI Data Analyst tab connects to the `agentic_framework` backend. Each submission is an independent question, executed synchronously inside the Dash callback. Inputs are limited to 1,500 characters. The application does not yet implement authentication, per-user request quotas or a global token budget; model retries and analysis-loop bounds are not substitutes for those controls.

Before indicator discovery, the backend classifies the request:

| Classification | Behaviour |
| --- | --- |
| `supported` | Analyse the question |
| `partially_supported` | Extract the relevant analytical question and pass only that text to subsequent model stages |
| `needs_clarification` | Request additional details and stop |
| `out_of_scope` | Explain the scope restriction and stop |

For partial requests, the interface displays the question used for analysis. Scope notices are returned when the callback completes.

Successful analyses display an answer, available query results, SQL and indicator metadata. The displayed table represents the first successful query; the answer may also use subsequent queries. Incomplete analyses can retain available results.

Scope classification and analytical interpretation remain model-dependent and can make mistakes. See the [agent documentation](../agentic_framework/README.md) for architecture and limitations.

### Local configuration

From the repository root:

```powershell
python -m pip install -r agentic_framework/requirements.txt
$env:ENABLE_AI_ANALYST = "1"
$env:AGENT_UI_LIVE = "1"
$env:AGENT_SKIP_S3 = "1"
python -m dash_app.app
```

Configure `HF_TOKEN`, and optionally `MODEL_NAME` and `FALLBACK_MODEL_NAME`, in the process environment or the ignored agent `.env` file. `model_runtime.py` uses the OpenAI SDK with the Hugging Face router, bounded retries for temporary HTTP errors and an optional fallback retained for the rest of a question. Never commit credentials.

| Variable | Purpose |
| --- | --- |
| `ENABLE_AI_ANALYST=1` | Display the AI analyst interface; disabled by default |
| `AGENT_UI_LIVE=1` | Allow analysis submissions |
| `AGENT_SKIP_S3=1` | Disable agent dataset writes to S3; required by the GUI |
| `HF_TOKEN` | Authenticate model requests |
| `MODEL_NAME` | Select the primary model; defaults to `Qwen/Qwen3.5-9B` |
| `FALLBACK_MODEL_NAME` | Optionally configure a fallback model |

The population globe still requires access to its S3 dataset. Disabling agent writes does not disable population reads.

### Tests

```powershell
python -m pytest dash_app/agent/tests -q
```

GUI tests cover rendering, configuration gates, scope messages and error handling. Backend tests cover decomposition, routing, discovery, retrieval and analytical execution.

## Docker configuration

The production image uses `python:3.13-slim` and includes dashboard dependencies, source code, CSS assets, Gunicorn and AWS Lambda Web Adapter.

Gunicorn listens on port `8080`. The adapter forwards incoming Lambda requests to the application server. Gunicorn loads the Flask server exposed by Dash through `dash_app.app:server`.

Build locally from the repository root if required:

```powershell
docker build -f dash_app/Dockerfile -t population-dashboard .
```

Docker Desktop is not required for the GitHub Actions build, which runs on a hosted runner.

## AWS deployment

### Configuration and promotion

Preprod and production are separate Lambda functions. Updating an image does not copy environment variables, memory, timeout settings or execution-role permissions.

Configure each function independently. Preserve production's existing population/S3 settings when adding the AI analyst configuration. Local `.env` files are not automatically available in Lambda and must not be included in the image.

Test the image in preprod, record production's current image for rollback, then promote the tested image using its resolved ECR digest. Verify that the production endpoint targets the intended function version or alias.

The Dockerfile includes both `dash_app` and `agentic_framework`, together with their dependencies. Set `ENABLE_AI_ANALYST=1`, `AGENT_UI_LIVE=1`, `AGENT_SKIP_S3=1` and `HF_TOKEN` on each Lambda function that should serve live analysis. The image does not enable these flags or copy the agent `.env` file. The bundled Gunicorn configuration has a 60-second worker timeout; check Lambda and request timeouts against the duration of multi-step analysis.

### Build and publish

The existing GitHub Actions dashboard workflow is manually triggered from `main`. It runs CI, authenticates to AWS using OIDC, builds the `linux/amd64` Docker image, publishes it to ECR with a unique tag and records the image URI in the workflow summary.

Image publishing and Lambda deployment are separate operations. Publishing a new image does not automatically update the running dashboard function.

### Update the dashboard Lambda

After tests pass and the intended production feature configuration is verified, copy the new ECR image URI from the workflow summary. Record the currently deployed image URI for rollback before updating.

```powershell
aws lambda get-function `
  --function-name population-dashboard `
  --region eu-north-1 `
  --query 'Code.ResolvedImageUri' `
  --output text
```

```powershell
$imageUri = "<NEW_ECR_IMAGE_URI>"

aws lambda update-function-code `
  --function-name population-dashboard `
  --image-uri $imageUri `
  --region eu-north-1

aws lambda wait function-updated-v2 `
  --function-name population-dashboard `
  --region eu-north-1
```

Verify the public HTTPS endpoint and inspect CloudWatch logs. If rollback is required, repeat the update using the previously recorded image URI.

### AWS permissions

The GitHub deployment role permits OIDC-authenticated image publishing to ECR. The dashboard Lambda execution role permits the application to read the required S3 object and write CloudWatch logs.

The browser does not require AWS credentials or direct S3 access. Production uses the Lambda execution role rather than a developer's local AWS login session. Credentials must not be embedded in source code or Docker images.

## Monitoring and costs

AWS Lambda provides on-demand execution suitable for intermittent portfolio traffic. Trade-offs include cold starts, invocation timeouts, concurrency limits and independent execution-environment caches.

CloudWatch provides logs, invocation duration, error and memory information. Use Lambda REPORT entries and browser network/performance recordings to distinguish infrastructure initialization, backend callbacks and frontend rendering. Measure cold and warm requests separately; repeated browser refreshes alone do not guarantee cold starts.

A monthly AWS budget and billing alerts can help monitor spending, but alerts do not enforce a hard cost limit.

## Known limitations

- Process-local caches are not automatically refreshed when ingestion updates S3.
- Separate execution environments may temporarily serve different data snapshots.
- Concurrent cache misses can duplicate retrieval work.
- Lambda cold starts and initial browser asset loading remain possible.
- The populated globe still requires successful data retrieval and processing.
- Retrieval error handling does not cover every possible malformed dataset or visualization failure.
- AWS population storage configuration is currently defined in Python.
- No multi-economy comparison or interactive map-year selector.
- Browser rotation and responsive behaviour need broader automated coverage; extreme vertical globe rotation may require resetting the view.
- No comprehensive Great Expectations validation suite yet.
- Lambda image updates are not yet fully automated.
- AI requests depend on external services; scope classification, analytical interpretation, latency and availability remain limitations.

## Planned improvements

### Data engineering

- [ ] Broader data-quality validation.
- [ ] Scheduled ingestion and dataset freshness metadata.
- [ ] Cache invalidation and refresh strategy.
- [ ] Preserve the last successful dataset if refresh fails.
- [ ] Evaluate a separate map snapshot if deployed measurements justify it.

### Dashboard and deployment

- [x] Profile startup and dependency imports locally.
- [x] Decouple GUI initialization from population retrieval.
- [x] Introduce lazy loading and process-local caching.
- [x] Add callback-level loading, failure and retry logic.
- [ ] Complete browser-level recovery and loading-state verification.
- [ ] Benchmark deployed cold/warm and end-to-end browser performance.
- [ ] Automate Lambda image updates.
- [ ] Expand automated browser and responsive-layout tests.
- [ ] Investigate extreme globe-rotation behaviour.

### Agentic analytics

- [x] Integrate and publicly deploy the AI Data Analyst.
- [x] Display answers, available query results, SQL and metadata.
- [x] Add scope messages and show the analysed portion of partial requests.
- [ ] Improve handling of mixed requests containing underspecified analytical questions.
- [ ] Support validated sex disaggregation.
- [ ] Expand live regression evaluation and evidence presentation.
- [ ] Strengthen request limits, usage controls and operational monitoring.

## Data source

Population observations are retrieved from the World Bank:

- [SP.POP.TOTL — Population, total](https://data.worldbank.org/indicator/SP.POP.TOTL)
- [World Bank Indicators API documentation](https://datahelpdesk.worldbank.org/knowledgebase/topics/125589-developer-information)

World Bank economies include territories as well as sovereign countries. Aggregate groups are retained in the source dataset but excluded from individual-economy visualizations. Refer to the World Bank's applicable attribution and usage terms when redistributing data.

## Project repository

[World Population Interactive Visualisation](https://github.com/Seif-Wessam/world-population-interactive-visualisation)

