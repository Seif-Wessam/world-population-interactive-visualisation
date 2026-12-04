from time import perf_counter
import json
import time
import asyncio
from queue import Queue
from threading import Thread
from flask import Response, request
from plotly.utils import PlotlyJSONEncoder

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
@server.route("/test-agent-stream", methods=["POST"])
def test_agent_stream():

    from agentic_framework.main import answer_question
    from agentic_framework.llm_client import QuestionScopeError
    from dash_app.agent.agent_callbacks import (
        render_analysis,
        render_scope_error,
    )
    if not ENABLE_AI_ANALYST:
        return {"error": "AI Analyst disabled."}, 403
    if os.getenv("AGENT_UI_LIVE") != "1":
        return {"error": "Live analysis disabled."}, 403
    if os.getenv("AGENT_SKIP_S3") != "1":
        return {"error": "Agent writes must be disabled."}, 403

    payload = request.get_json(silent=True) or {}

    if not isinstance(payload, dict):
        return {"error": "Invalid request."}, 400

    question = payload.get("question", "")

    if not isinstance(question, str):
        return {"error": "Invalid question."}, 400

    question = question.strip()

    if not question or len(question) > 1500:
        return {"error": "Invalid question length."}, 400

    events = Queue()

    def run_pipeline():

        try:
            outcome = asyncio.run(
                answer_question(
                    question,
                    on_progress=events.put,
                )
            )

            results, sql, metadata = render_analysis(outcome)
            events.put({
                "type": "result",
                "results": results,
                "sql": sql,
                "metadata": metadata,
                "status": outcome.get("analysis_status"),
            })

        except QuestionScopeError as exc:
             events.put({
                "type": "scope_error",
                "results": render_scope_error(exc),
                "message": str(exc),
            })
        except Exception:
            server.logger.exception("Streaming analysis failed")

            events.put({
                "type": "error",
                "message": "Analysis failed.",
            })

        finally:
            events.put(None)

    def generate():

        worker = Thread(
            target=run_pipeline,
            daemon=True,
        )

        worker.start()

        while True:

            event = events.get()

            if event is None:
                break

            yield json.dumps(
                event,
                cls=PlotlyJSONEncoder,
            ) + "\n"

        worker.join()

    return Response(
        generate(),
        mimetype="application/x-ndjson",
        headers={"Cache-Control": "no-cache"},
    )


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