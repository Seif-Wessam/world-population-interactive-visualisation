from time import perf_counter

startup_start = perf_counter()

import os

from dash import Dash, dcc, html

from dash_app.callbacks import register_callbacks
from dash_app.layout import create_layout


ENABLE_AI_ANALYST = (
    os.getenv("ENABLE_AI_ANALYST", "0") == "1"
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


tabs = [
    dcc.Tab(
        label="Population Globe",
        value="globe",
        children=create_layout(),
    ),
]


if ENABLE_AI_ANALYST:

    from dash_app.agent.agent_callbacks import (
        register_agent_callbacks,
    )

    from dash_app.agent.agent_layout import (
        create_agent_layout,
    )

    tabs.append(
        dcc.Tab(
            label="AI Data Analyst",
            value="agent",
            children=html.Main(
                create_agent_layout(),
                className="explorer-shell",
            ),
        )
    )


app.layout = html.Div([
    dcc.Tabs(
        id="application-tabs",
        value="globe",
        children=tabs,
    ),
])


register_callbacks(app)

if ENABLE_AI_ANALYST:
    register_agent_callbacks(app)


print(
    f"[CONFIG] AI Analyst enabled: {ENABLE_AI_ANALYST}",
    flush=True,
)

print(
    f"[PERF] Total application initialization: "
    f"{perf_counter() - startup_start:.3f}s",
    flush=True,
)


if __name__ == "__main__":
    app.run(debug=False)