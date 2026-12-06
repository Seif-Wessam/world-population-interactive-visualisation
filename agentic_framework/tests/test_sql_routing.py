import pytest

from agentic_framework import llm_client, model_runtime


PRIMARY = "general-model"
CODER = "sql-specialist"
FALLBACK = "fallback-model"


@pytest.fixture(autouse=True)
def configure_models(monkeypatch):
    monkeypatch.setattr(model_runtime, "model", PRIMARY)
    monkeypatch.setattr(model_runtime, "sql_model", CODER)
    monkeypatch.setattr(model_runtime, "fallback_model", FALLBACK)


def test_sql_model_routing(monkeypatch):
    calls = []

    def fake_generate_sql(*args):
        calls.append(model_runtime._active_model.get())
        assert model_runtime._allow_fallback.get() is False
        return "SELECT value FROM observations"

    monkeypatch.setattr(
        llm_client,
        "generate_sql",
        fake_generate_sql,
    )

    with model_runtime.model_session():

        result = llm_client.generate_routed_sql(
            "question", "schema", []
        )

        assert result == "SELECT value FROM observations"
        assert calls == [CODER]

        # Original context must be restored.
        assert model_runtime._active_model.get() == PRIMARY
        assert model_runtime._allow_fallback.get() is True


def test_sql_model_falls_back_to_general_model(monkeypatch):
    calls = []

    def fake_generate_sql(*args):
        active = model_runtime._active_model.get()
        calls.append(active)

        if active == CODER:
            raise model_runtime.ModelUnavailableError(
                "Provider unavailable"
            )

        return "SELECT value FROM observations"

    monkeypatch.setattr(
        llm_client,
        "generate_sql",
        fake_generate_sql,
    )

    with model_runtime.model_session():

        result = llm_client.generate_routed_sql(
            "question", "schema", []
        )

        assert result == "SELECT value FROM observations"
        assert calls == [CODER, PRIMARY]
        assert model_runtime._active_model.get() == PRIMARY


def test_existing_fallback_context_is_preserved(monkeypatch):
    calls = []

    def fake_generate_sql(*args):
        active = model_runtime._active_model.get()
        calls.append(active)

        if active == CODER:
            raise model_runtime.ModelUnavailableError(
                "Provider unavailable"
            )

        return "SELECT value FROM observations"

    monkeypatch.setattr(
        llm_client,
        "generate_sql",
        fake_generate_sql,
    )

    with model_runtime.model_session(
        selected_model=FALLBACK
    ):

        llm_client.generate_routed_sql(
            "question", "schema", []
        )

        assert calls == [CODER, FALLBACK]
        assert model_runtime._active_model.get() == FALLBACK


def test_routing_disabled(monkeypatch):
    calls = []

    monkeypatch.setattr(
        model_runtime,
        "sql_model",
        "",
    )

    def fake_generate_sql(*args):
        calls.append(model_runtime._active_model.get())
        return "SELECT value FROM observations"

    monkeypatch.setattr(
        llm_client,
        "generate_sql",
        fake_generate_sql,
    )

    with model_runtime.model_session():

        llm_client.generate_routed_sql(
            "question", "schema", []
        )

        assert calls == [PRIMARY]


def test_unexpected_error_is_not_hidden(monkeypatch):

    def fake_generate_sql(*args):
        raise ValueError("Unexpected error")

    monkeypatch.setattr(
        llm_client,
        "generate_sql",
        fake_generate_sql,
    )

    with model_runtime.model_session():

        with pytest.raises(ValueError, match="Unexpected error"):
            llm_client.generate_routed_sql(
                "question", "schema", []
            )

        assert model_runtime._active_model.get() == PRIMARY
        assert model_runtime._allow_fallback.get() is True


