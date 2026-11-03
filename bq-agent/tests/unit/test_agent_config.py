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

"""Unit tests for the bq-agent ADK configuration and A2A agent card."""

import inspect
import os
from pathlib import Path

import pytest
from google.adk.models import Gemini

from app.agent import app, root_agent
from app.app_utils.a2a import build_agent_card
from app.tools import find_similar_bugs


def test_agent_and_app_names() -> None:
    """The root agent and ADK App expose the expected names."""
    assert root_agent.name == "bq_agent"
    assert app.name == "app"
    assert app.root_agent is root_agent


def test_model_is_read_from_config_not_hardcoded() -> None:
    """The agent reads its Gemini model name from MODEL env config."""
    assert isinstance(root_agent.model, Gemini)
    assert root_agent.model.model == os.environ["MODEL"]

    agent_source = (Path(__file__).parents[2] / "app" / "agent.py").read_text()
    assert '"gemini-3.5-flash"' not in agent_source
    assert "'gemini-3.5-flash'" not in agent_source


def test_find_similar_bugs_tool_signature() -> None:
    """The agent exposes a single tool find_similar_bugs(query: str) -> str."""
    assert len(root_agent.tools) == 1
    tool_fn = root_agent.tools[0]
    assert tool_fn is find_similar_bugs

    sig = inspect.signature(find_similar_bugs)
    params = list(sig.parameters.values())
    assert len(params) == 1
    assert params[0].name == "query"
    assert params[0].annotation in (str, "str")
    assert sig.return_annotation in (str, "str")


@pytest.mark.asyncio
async def test_a2a_agent_card_single_skill_and_reachable_url() -> None:
    """The A2A card exposes a single bug-search skill with an example and reachable URL."""
    public_url = "http://203.0.113.42:8080"
    card = await build_agent_card(root_agent, app_url=public_url)

    assert len(card.skills) == 1
    skill = card.skills[0]
    assert skill.id == "find_similar_bugs"
    assert skill.examples
    assert any("FastAPI" in ex for ex in skill.examples)

    assert card.supported_interfaces
    for iface in card.supported_interfaces:
        assert iface.url == f"{public_url}/a2a/app"
    versions = sorted(i.protocol_version for i in card.supported_interfaces)
    assert versions == ["0.3", "1.0"]
