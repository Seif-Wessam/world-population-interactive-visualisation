"""Dash event handling for the agent. No LLM calls at module import time."""

import asyncio
import os

import pandas as pd
from dash import Input, Output, State, dash_table, html
from dash.exceptions import PreventUpdate
from agentic_framework.llm_client import QuestionScopeError


def run_agent(question: str) -> dict:
    """Thin adapter to the existing asynchronous analytics pipeline.

    Development-only synchronous adapter. Do not expose this directly from a
    public Lambda callback; use a bounded background job worker first.
    """
    from agentic_framework.main import answer_question

    return asyncio.run(answer_question(question))


def render_result(outcome: dict):
    """Convert analytical results into Dash presentation components."""
    df = outcome.get("results")

    if df is not None and not isinstance(df, pd.DataFrame):
        raise TypeError("Agent results must be a pandas DataFrame or None.")

    selections = outcome.get("selections", [])

    if df is None:
        table = html.P("No query result is available.")
        row_count = 0
    else:
        row_count = len(df)
        clean = df.astype(object).where(pd.notna(df), None)

        # Keep your existing dash_table.DataTable(...) construction here.
        table = dash_table.DataTable(
            id="agent-result-table",
            data=clean.to_dict("records"),
            columns=[
                {"name": str(column), "id": str(column)}
                for column in df.columns
            ],
            page_size=15,
            sort_action="native",
            filter_action="native",
            style_table={"overflowX": "auto"},
            style_cell={
                "fontFamily": "Segoe UI, Arial, sans-serif",
                "fontSize": "13px",
                "textAlign": "left",
                "padding": "10px",
                "minWidth": "100px",
            },
            style_header={
                "fontWeight": "600",
                "backgroundColor": "#f5f6fa",
            },
        )

    summary = html.P(
        f"{len(selections)} indicator(s) · {row_count} result row(s)",
        className="agent-summary",
    )
    metadata = html.Ul([
        html.Li(
            f"{s.get('metric', 'Indicator')}: "
            f"{s['database_id']} / {s['indicator_id']} "
            f"({s['country_code']}, {s['start_year']}-{s['end_year']})"
        )
        for s in selections
    ])
    return summary, table, outcome.get("sql") or "", metadata


def render_scope_notice(outcome):
    """Explain which part of a mixed request was processed."""
    if outcome.get("scope_status") != "partially_supported":
        return None

    question = outcome.get("analysis_question")

    if not isinstance(question, str) or not question.strip():
        raise ValueError(
            "Partial results require a nonempty analysis_question."
        )

    return html.Div(
        [
            html.Strong(
                "Only the World Bank data portion of your "
                "request was processed."
            ),
            html.P("Question used for this analysis:"),
            html.Blockquote(
                question.strip(),
                className="agent-scope-question",
            ),
        ],
        id="agent-scope-notice",
        className="agent-alert agent-alert--info",
        role="status",
    )


def render_scope_error(error):
    """Present an expected scope stop with a clear heading."""
    titles = {
        "out_of_scope": "Question outside this app's scope",
        "needs_clarification": "Please add more details",
        "invalid_decision": "Question could not be validated",
    }

    variant = (
        "warning"
        if error.status == "needs_clarification"
        else "error"
    )

    return html.Div(
        [
            html.Strong(titles[error.status]),
            html.P(str(error)),
        ],
        className=f"agent-alert agent-alert--{variant}",
        role="alert",
    )


def render_analysis(outcome: dict):
    """Display workflow status, answer, and preserved query results."""
    labels = {
        "complete": (
            "Answer generated.",
            "#166534",
        ),
        "partial": (
            "Analysis incomplete — available results are shown below.",
            "#92400e",
        ),
        "failed": (
            "Analysis could not produce a query result.",
            "#991b1b",
        ),
    }

    status = outcome.get("analysis_status")
    if status not in labels:
        raise ValueError("Unexpected analysis status.")

    answer = outcome.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("Expected a non-empty answer.")

    summary, table, sql, metadata = render_result(outcome)
    label, color = labels[status]

    content = [
        html.P(
            label,
            id="agent-analysis-status",
            role="status",
            style={"color": color, "fontWeight": "600"},
        ),
        html.H3("Answer"),
        html.Div(
            answer.strip(),
            id="agent-answer",
            style={
                "whiteSpace": "pre-wrap",
                "lineHeight": "1.6",
                "marginBottom": "12px",
            },
        ),
        html.P(
            "AI-generated explanation. Review the available data "
            "and SQL for supporting evidence.",
            className="hint",
        ),
    ]

    if outcome.get("results") is not None:
        content.extend([
            html.H3("Available query result"),
            html.P(
                "This table preserves the first successful query. "
                "Additional calculations may have been used in the answer.",
                className="hint",
            ),
        ])

    content.extend([summary, table])

    scope_notice = render_scope_notice(outcome)
    if scope_notice is not None:
        content.insert(0, scope_notice)

    return html.Div(content), sql, metadata

def register_agent_callbacks(app):
    app.clientside_callback(
        """
        async function(n_clicks, question) {

            const noUpdate = window.dash_clientside.no_update;

            if (!n_clicks) {
                return [noUpdate, noUpdate, noUpdate];
            }

            question = (question || "").trim();

            if (!question || question.length > 1500) {
                return ["Please enter a valid question.", "", null];
            }

            const stages = [
                "Question decomposition",
                "Indicator discovery",
                "Data retrieval and normalization",
                "Data validation and consolidation",
                "DuckDB preparation",
                "SQL generation",
                "Final analysis"
            ];

            const setProps = window.dash_clientside.set_props;

            setProps("agent-submit", {
                disabled: true,
                children: "Analysing..."
            });

            setProps("agent-progress-container", {
                style: {
                    display: "block",
                    marginTop: "20px",
                    marginBottom: "20px"
                }
            });

            setProps("agent-progress-bar", {
                value: 0
            });

            setProps("agent-progress-text", {
                children: "0/7 — Starting analysis"
            });

            setProps("agent-progress-next", {
                children: "In progress: " + stages[0]
            });

            setProps("agent-results", {
                children: ""
            });

            setProps("agent-sql", {
                children: ""
            });

            setProps("agent-metadata", {
                children: null
            });

            let terminalEvent = null;

            try {

                const response = await fetch(
                    "/test-agent-stream",
                    {
                        method: "POST",
                        headers: {
                            "Content-Type": "application/json"
                        },
                        body: JSON.stringify({question})
                    }
                );

                if (!response.ok) {

                    const error = await response.json()
                        .catch(() => ({}));

                    throw new Error(
                        error.error ||
                        "Request failed: " + response.status
                    );
                }

                const reader = response.body.getReader();
                const decoder = new TextDecoder();

                let buffer = "";

                function processLine(line) {

                    if (!line.trim()) return;

                    const event = JSON.parse(line);

                    if (event.type === "progress") {

                        setProps("agent-progress-bar", {
                            value: event.step
                        });

                        setProps("agent-progress-text", {
                            children:
                                event.step + "/" +
                                event.total + " — " +
                                event.stage + " completed"
                        });

                        setProps("agent-progress-next", {
                            children: event.step < event.total
                                ? "In progress: " + stages[event.step]
                                : "Preparing results..."
                        });

                    } else if (
                        event.type === "result" ||
                        event.type === "scope_error" ||
                        event.type === "error"
                    ) {
                        terminalEvent = event;
                    }
                }

                try {

                    while (true) {

                        const {done, value} = await reader.read();

                        if (done) break;

                        buffer += decoder.decode(
                            value,
                            {stream: true}
                        );

                        const lines = buffer.split("\\n");

                        buffer = lines.pop();

                        for (const line of lines) {
                            processLine(line);
                        }
                    }

                    buffer += decoder.decode();

                    if (buffer.trim()) {
                        processLine(buffer);
                    }

                } finally {
                    reader.releaseLock();
                }

                if (!terminalEvent) {
                    throw new Error(
                        "The analysis stream ended unexpectedly."
                    );
                }

                if (terminalEvent.type === "result") {

                    const statusLabels = {
                        complete: "Analysis complete",
                        partial: "Analysis partially complete",
                        failed: "Analysis unsuccessful"
                    };

                    setProps("agent-progress-text", {
                        children:
                            statusLabels[terminalEvent.status] ||
                            "Analysis finished"
                    });

                    setProps("agent-progress-next", {
                        children: ""
                    });

                    return [
                        terminalEvent.results,
                        terminalEvent.sql || "",
                        terminalEvent.metadata || null
                    ];
                }

                if (terminalEvent.type === "scope_error") {

                    setProps("agent-progress-text", {
                        children: "Analysis stopped — question scope"
                    });

                    setProps("agent-progress-next", {
                        children: ""
                    });

                    return [
                        terminalEvent.results ||
                            terminalEvent.message,
                        "",
                        null
                    ];
                }

                throw new Error(
                    terminalEvent.message || "Analysis failed."
                );

            } catch (error) {

                setProps("agent-progress-text", {
                    children: "Analysis interrupted"
                });

                setProps("agent-progress-next", {
                    children: ""
                });

                return [
                    error.message,
                    "",
                    null
                ];

            } finally {

                setProps("agent-submit", {
                    disabled: false,
                    children: "Run analysis"
                });
            }
        }
        """,
        Output("agent-results", "children"),
        Output("agent-sql", "children"),
        Output("agent-metadata", "children"),
        Input("agent-submit", "n_clicks"),
        State("agent-question", "value"),
        prevent_initial_call=True,
        )
    def submit_question(n_clicks, question):
        if not n_clicks:
            raise PreventUpdate

        # Every callback branch must return exactly three values.
        def message_result(message):
            return html.P(message), "", None

        question = (question or "").strip()

        if not question:
            return message_result("Please enter a question.")

        if len(question) > 1500:
            return message_result(
                "Question exceeds 1,500 characters."
            )

        if os.getenv("AGENT_UI_LIVE") != "1":
            return message_result(
                "Live analysis is disabled. "
                "Set AGENT_UI_LIVE=1 to enable AI analysis."
            )

        # Require explicit no-write configuration.
        if os.getenv("AGENT_SKIP_S3") != "1":
            return message_result(
                "Set AGENT_SKIP_S3=1 before starting the app."
            )

        try:
            outcome = run_agent(question)
            return render_analysis(outcome)
        except QuestionScopeError as exc:
            return message_result(str(exc))

        except Exception:
            app.logger.exception("Agent analysis failed")
            return message_result(
                "Analysis failed. Check the server logs for details."
            )
        except QuestionScopeError as exc:
            return render_scope_error(exc), "", None
