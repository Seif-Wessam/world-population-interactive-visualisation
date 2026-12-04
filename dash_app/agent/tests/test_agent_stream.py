import importlib
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Barrier

import pandas as pd
import pytest

from agentic_framework import main

@pytest.fixture
def dashboard(monkeypatch):

    module = importlib.import_module("dash_app.app")

    monkeypatch.setattr(
        module, "ENABLE_AI_ANALYST", True
    )

    monkeypatch.setenv("AGENT_UI_LIVE", "1")
    monkeypatch.setenv("AGENT_SKIP_S3", "1")

    return module


def make_outcome(answer="Test analytical answer"):

    return {
        "answer": answer,
        "analysis_status": "complete",
        "results": pd.DataFrame({
            "year": [2023],
            "population": [1000000],
        }),
        "sql": "SELECT year, population FROM observations",
        "selections": [],
    }


def progress_event(step):

    return {
        "type": "progress",
        "step": step,
        "total": 7,
        "stage": f"Stage {step}",
    }


def read_events(response):

    return [
        json.loads(line)
        for line in response.get_data().splitlines()
        if line.strip()
    ]


def test_stream_returns_seven_ordered_events(
    dashboard, monkeypatch
):

    async def fake_pipeline(question, on_progress=None):

        for step in range(1, 8):
            on_progress(progress_event(step))

        return make_outcome()

    monkeypatch.setattr(
        main, "answer_question", fake_pipeline
    )

    with dashboard.server.test_client() as client:

        response = client.post(
            "/test-agent-stream",
            json={"question": "Population of Egypt?"},
            buffered=True,
        )

        assert response.status_code == 200

        events = read_events(response)

    assert len(events) == 8

    assert [event["step"] for event in events[:-1]] == [
        1, 2, 3, 4, 5, 6, 7
    ]

    assert all(
        event["type"] == "progress"
        for event in events[:-1]
    )

    assert events[-1]["type"] == "result"
    assert events[-1]["status"] == "complete"


def test_progress_arrives_before_pipeline_finishes(
    dashboard, monkeypatch
):

    allow_completion = Event()
    pipeline_finished = Event()

    async def fake_pipeline(question, on_progress=None):

        on_progress(progress_event(1))

        try:
            if not allow_completion.wait(timeout=5):
                raise RuntimeError(
                    "Consumer did not receive first event"
                )

            for step in range(2, 8):
                on_progress(progress_event(step))

            return make_outcome()

        finally:
            pipeline_finished.set()

    monkeypatch.setattr(
        main, "answer_question", fake_pipeline
    )

    with dashboard.server.test_client() as client:

        response = None

        try:
            response = client.post(
                "/test-agent-stream",
                json={"question": "Population?"},
                buffered=False,
            )

            iterator = iter(response.response)

            first_event = json.loads(next(iterator))

            assert first_event["type"] == "progress"
            assert first_event["step"] == 1

            assert not pipeline_finished.is_set()

            allow_completion.set()

            remaining = [
                json.loads(chunk)
                for chunk in iterator
            ]

            assert remaining[-1]["type"] == "result"
            assert pipeline_finished.is_set()

        finally:
            allow_completion.set()

            if response is not None:
                response.close()


def test_worker_exception_terminates_stream(
    dashboard, monkeypatch
):

    async def broken_pipeline(question, on_progress=None):

        on_progress(progress_event(1))

        raise RuntimeError("secret backend error")

    monkeypatch.setattr(
        main, "answer_question", broken_pipeline
    )

    with dashboard.server.test_client() as client:

        response = client.post(
            "/test-agent-stream",
            json={"question": "Population?"},
            buffered=True,
        )

        events = read_events(response)

    assert len(events) == 2

    assert events[0]["type"] == "progress"
    assert events[1]["type"] == "error"

    assert "Analysis failed" in events[1]["message"]

    assert "secret backend error" not in str(events)


def test_concurrent_requests_are_isolated(
    dashboard, monkeypatch
):

    barrier = Barrier(2, timeout=5)

    async def fake_pipeline(question, on_progress=None):

        barrier.wait()

        for step in range(1, 8):

            event = progress_event(step)
            event["stage"] = f"{question}: stage {step}"

            on_progress(event)

        return make_outcome(answer=question)

    monkeypatch.setattr(
        main, "answer_question", fake_pipeline
    )

    def submit(question):

        with dashboard.server.test_client() as client:

            response = client.post(
                "/test-agent-stream",
                json={"question": question},
                buffered=True,
            )

            return read_events(response)

    with ThreadPoolExecutor(max_workers=2) as executor:

        future_a = executor.submit(submit, "Egypt")
        future_b = executor.submit(submit, "Switzerland")

        events_a = future_a.result(timeout=15)
        events_b = future_b.result(timeout=15)

    assert len(events_a) == 8
    assert len(events_b) == 8

    assert all(
        event["stage"].startswith("Egypt:")
        for event in events_a[:-1]
    )

    assert all(
        event["stage"].startswith("Switzerland:")
        for event in events_b[:-1]
    )

    assert events_a[-1]["type"] == "result"
    assert events_b[-1]["type"] == "result"

    assert "Egypt" in json.dumps(events_a[-1])
    assert "Switzerland" not in json.dumps(events_a[-1])

    assert "Switzerland" in json.dumps(events_b[-1])
    assert "Egypt" not in json.dumps(events_b[-1])


@pytest.mark.parametrize(
    "question",
    ["", "   ", "x" * 1501, None, 123],
)
def test_invalid_question(
    dashboard, monkeypatch, question
):

    pipeline_called = Event()

    async def unexpected_pipeline(*args, **kwargs):
        pipeline_called.set()
        raise AssertionError("Pipeline should not run")

    monkeypatch.setattr(
        main, "answer_question", unexpected_pipeline
    )

    with dashboard.server.test_client() as client:

        response = client.post(
            "/test-agent-stream",
            json={"question": question},
        )

    assert response.status_code == 400
    assert not pipeline_called.is_set()


@pytest.mark.parametrize(
    "variable",
    ["AGENT_UI_LIVE", "AGENT_SKIP_S3"],
)
def test_environment_protection(
    dashboard, monkeypatch, variable
):

    monkeypatch.delenv(variable, raising=False)

    with dashboard.server.test_client() as client:

        response = client.post(
            "/test-agent-stream",
            json={"question": "Population?"},
        )

    assert response.status_code == 403


