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

"""Idempotently provision the Vertex AI Memory Bank for the Salesforce agent."""

import os
import vertexai

DISPLAY_NAME = os.environ.get("MEMORY_BANK_DISPLAY_NAME", "salesforce-agent-memory")
PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT")
LOCATION = os.environ.get("MEMORY_BANK_LOCATION", "us-central1")


def main() -> None:
    client = vertexai.Client(project=PROJECT, location=LOCATION)
    engine = None
    for existing in client.agent_engines.list():
        if getattr(existing.api_resource, "display_name", None) == DISPLAY_NAME:
            engine = existing
            print(f"Found existing Memory Bank '{DISPLAY_NAME}': {engine.api_resource.name}")
            break

    if engine is None:
        print(f"Creating Memory Bank '{DISPLAY_NAME}'...")
        engine = client.agent_engines.create(
            config={"display_name": DISPLAY_NAME}
        )
        print(f"Created Memory Bank '{DISPLAY_NAME}': {engine.api_resource.name}")

    memory_bank_id = engine.api_resource.name.split("/")[-1]
    print(f"MEMORY_BANK_ID={memory_bank_id}")


if __name__ == "__main__":
    main()
