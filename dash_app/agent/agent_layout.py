"""Presentation-only Dash components for the agentic analytics page."""

from dash import dcc, html


EXAMPLE_QUESTION = (
    "How did Egypt's total population change between 2000 and 2023? "
    "Report the population in both years, the absolute change in people, "
    "and the percentage change."
)


def create_agent_layout():
    """Build the agent page without making inference or network requests."""
    return html.Section(
        [
            html.Div(
                [
                    html.P("WORLD BANK / AI ANALYTICS", className="eyebrow"),
                    html.H2("Ask the World Bank data analyst"),
                    html.P(
                        "Describe the indicators, country and years you want to explore. "
                        "The agent discovers data through World Bank Data360 and "
                        "runs validated read-only SQL in DuckDB.",
                        className="subtitle",
                    ),
                ],
                className="agent-heading",
            ),
            html.Label("Your question", htmlFor="agent-question"),
            dcc.Textarea(
                id="agent-question",
                value=EXAMPLE_QUESTION,
                placeholder="Ask a question about World Bank indicators...",
                maxLength=1500,
                className="agent-question",
            ),
            html.Div(
                [
                    html.Button("Run analysis", id="agent-submit", n_clicks=0),
                    html.Span(
                        "Each submission is an independent question",
                        className="hint",
                    ),
                ],
                className="agent-actions",
            ),
            # serve the multi-thread output for the state of the analysis
            html.Div(
                [
                    html.Div(
                        "Ready to analyse",
                        id="agent-progress-text",
                        role="status",
                        style={
                            "fontSize": "14px",
                            "fontWeight": "600",
                            "marginBottom": "8px",
                        },
                    ),
                    html.Progress(
                        id="agent-progress-bar",
                        value=0,
                        max=7,
                        style={
                            "width": "100%",
                            "height": "12px",
                            "accentColor": "#2563eb",
                        },
                    ),
                    html.P(
                        "",
                        id="agent-progress-next",
                        className="hint",
                    ),
                ],
                id="agent-progress-container",
                style={
                    "display": "none",
                    "marginTop": "20px",
                    "marginBottom": "20px",
                },
            ),
            dcc.Loading(
                id="agent-loading",
                type="circle",
                children=html.Div(
                    [
                        html.P(
                            "Submit a question to see the analysis.",
                            id="agent-results",
                        ),
                        html.Div(id="agent-summary"),
                        html.Details(
                            [
                                html.Summary("Generated SQL"),
                                html.Pre(id="agent-sql", className="agent-sql"),
                            ],
                            className="agent-details",
                        ),
                        html.Details(
                            [
                                html.Summary("Selected indicators and metadata"),
                                html.Div(id="agent-metadata"),
                            ],
                            className="agent-details",
                        ),
                    ]
                ),
            ),
        ],
        className="panel agent-panel",
    )
