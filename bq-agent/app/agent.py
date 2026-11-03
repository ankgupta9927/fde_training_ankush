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

"""Bug Database specialist agent (ADK + BigQuery semantic search)."""

import os

from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.genai import types

from app.tools import find_similar_bugs

load_dotenv()

MODEL = os.environ["MODEL"]

AGENT_INSTRUCTION = """You are a specialist engineering incident and bug database assistant.
Your sole responsibility is to answer: "Have we seen this software problem before, and how was it fixed?"

Follow these rules on every request:
1. Always call `find_similar_bugs` with a concise problem description (exception, stack-trace terms, framework/language, and symptom).
2. Review the returned matches and their cosine distances:
   - Only report incidents that are genuinely relevant to the user's reported problem (typically low cosine distance and matching symptom/technology).
   - For each relevant match, provide a concise, practical summary of the incident and its concrete resolution, and ALWAYS cite its `bug_id` (e.g., `BUG-1001`).
3. Stay strictly grounded in the output of `find_similar_bugs`:
   - Summarize only what `find_similar_bugs` returns.
   - Never invent or fabricate incidents, `bug_id`s, resolutions, or technical details.
   - If `find_similar_bugs` returns no matches, reports that the service is unavailable, or only returns incidents that are unrelated to the query, clearly state that no relevant similar bugs were found in the internal bug database.
"""

root_agent = Agent(
    # Keep in sync with create_params.root_agent_name in agents-cli-manifest.yaml:
    # telemetry reports this name as gen_ai.agent.name, and agents-cli reports the
    # manifest's value.
    name="bq_agent",
    model=Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    description=(
        "Performs semantic search over the internal BigQuery bug database "
        "(code_assist_bugs.known_bugs) to find similar past engineering "
        "incidents and their resolutions."
    ),
    instruction=AGENT_INSTRUCTION,
    tools=[find_similar_bugs],
)

app = App(
    root_agent=root_agent,
    name="app",
)
