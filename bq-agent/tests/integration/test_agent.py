# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Integration tests for bq-agent against the live BigQuery known_bugs table."""

from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.agent import root_agent


def _run_agent_query(prompt: str) -> str:
    session_service = InMemorySessionService()
    session = session_service.create_session_sync(user_id="test_user", app_name="test")
    runner = Runner(agent=root_agent, session_service=session_service, app_name="test")

    message = types.Content(
        role="user",
        parts=[types.Part.from_text(text=prompt)],
    )
    events = list(
        runner.run(
            new_message=message,
            user_id="test_user",
            session_id=session.id,
            run_config=RunConfig(streaming_mode=StreamingMode.SSE),
        )
    )
    assert len(events) > 0, "Expected at least one event"

    texts: list[str] = []
    for event in events:
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.text:
                    texts.append(part.text)
    full_text = "".join(texts).strip()
    assert full_text, "Expected non-empty text response from agent"
    return full_text


def test_agent_returns_matching_incident_with_bug_id_and_resolution() -> None:
    """A problem matching BUG-1001 returns that incident with its bug_id and fix."""
    response = _run_agent_query(
        "FastAPI returns a 500 on startup after upgrading pydantic from v1 to v2."
    )
    assert "BUG-1001" in response
    assert any(
        term in response.lower()
        for term in ("pydantic", "configdict", "model_rebuild", "bump-pydantic")
    )


def test_agent_does_not_fabricate_on_unrelated_query() -> None:
    """An unrelated query does not fabricate incidents or cite unrelated fixes."""
    response = _run_agent_query(
        "What is the best recipe for baking sourdough bread at high altitude?"
    )
    assert "no " in response.lower() or "not " in response.lower()
