import pytest

from dash_app.agent.agent_callbacks import (
    render_analysis,
    render_scope_error,
    render_scope_notice,
)
from agentic_framework.llm_client import QuestionScopeError


QUESTION = "What was Australia's total population in 2023?"


def text_content(component):
    """Collect text from a Dash component tree."""
    if component is None:
        return ""

    if isinstance(component, str):
        return component

    if isinstance(component, (list, tuple)):
        return " ".join(text_content(child) for child in component)

    return text_content(getattr(component, "children", None))


def test_partial_notice_shows_only_the_analysis_question():
    outcome = {
        "scope_status": "partially_supported",
        "analysis_question": QUESTION,
        "question": QUESTION + " Also write a Python game.",
    }

    notice = render_scope_notice(outcome)

    assert notice.id == "agent-scope-notice"
    assert QUESTION in text_content(notice)
    assert "Python game" not in text_content(notice)
    assert notice.role == "status"


def test_supported_request_has_no_partial_notice():
    assert render_scope_notice({
        "scope_status": "supported",
        "analysis_question": QUESTION,
    }) is None


@pytest.mark.parametrize("question", [None, "", "   ", 123])
def test_partial_notice_rejects_invalid_question(question):
    with pytest.raises(ValueError, match="analysis_question"):
        render_scope_notice({
            "scope_status": "partially_supported",
            "analysis_question": question,
        })


@pytest.mark.parametrize(
    "analysis_status",
    ["complete", "partial", "failed"],
)
def test_scope_notice_precedes_analysis_result(analysis_status):
    outcome = {
        "scope_status": "partially_supported",
        "analysis_question": QUESTION,
        "analysis_status": analysis_status,
        "answer": "Test response.",
        "results": None,
        "selections": [],
        "sql": None,
    }

    rendered, sql, metadata = render_analysis(outcome)

    assert rendered.children[0].id == "agent-scope-notice"
    assert QUESTION in text_content(rendered.children[0])
    assert "Test response." in text_content(rendered)
    assert sql == ""


@pytest.mark.parametrize(
    "status,title,variant",
    [
        (
            "out_of_scope",
            "Question outside this app's scope",
            "error",
        ),
        (
            "needs_clarification",
            "Please add more details",
            "warning",
        ),
        (
            "invalid_decision",
            "Question could not be validated",
            "error",
        ),
    ],
)
def test_scope_error_displays_reason(status, title, variant):
    error = QuestionScopeError(status)

    rendered = render_scope_error(error)

    assert title in text_content(rendered)
    assert str(error) in text_content(rendered)
    assert f"agent-alert--{variant}" in rendered.className
    assert rendered.role == "alert"