from time import perf_counter

startup_start = perf_counter()

from dash import Dash, dcc, html

from dash_app.callbacks import register_callbacks
from dash_app.layout import create_layout

from dash_app.agent.agent_callbacks import (
    register_agent_callbacks,
)
from dash_app.agent.agent_layout import (
    create_agent_layout,
)

print(
    f"[PERF] Imports: "
    f"{perf_counter() - startup_start:.3f}s",
    flush=True,
)


app = Dash(
    __name__,
    title="World Population Explorer",
)

server = app.server


app.layout = html.Div([
    dcc.Tabs(
        id="application-tabs",
        value="globe",
        children=[
            dcc.Tab(
                label="Population Globe",
                value="globe",
                children=create_layout(),
            ),
            dcc.Tab(
                label="AI Data Analyst",
                value="agent",
                children=html.Main(
                    create_agent_layout(),
                    className="explorer-shell",
                ),
            ),
        ],
    ),
])


register_callbacks(app)
register_agent_callbacks(app)


print(
    f"[PERF] Total application initialization: "
    f"{perf_counter() - startup_start:.3f}s",
    flush=True,
)


if __name__ == "__main__":
    app.run(debug=False)