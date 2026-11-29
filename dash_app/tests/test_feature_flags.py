import os
import subprocess
import sys

import pytest


@pytest.mark.parametrize("enabled", ["0", "1"])
def test_ai_feature_configuration(enabled):

    env = os.environ.copy()

    env["ENABLE_AI_ANALYST"] = enabled
    env["AGENT_UI_LIVE"] = "0"

    script = """
import os
import sys

from dash_app.app import app

enabled = os.environ["ENABLE_AI_ANALYST"] == "1"

tabs = app.layout.children[0].children

tab_values = [tab.value for tab in tabs]

assert "globe" in tab_values
assert ("agent" in tab_values) == enabled

agent_callbacks_registered = any(
    "agent-results.children" in key
    for key in app.callback_map
)

assert agent_callbacks_registered == enabled

assert (
    "dash_app.agent.agent_callbacks" in sys.modules
) == enabled

print("Feature configuration validated.")
"""

    result = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, (
        result.stdout + result.stderr
    )