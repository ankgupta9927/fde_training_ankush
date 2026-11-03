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

"""Unit tests for find_similar_bugs (embedding, VECTOR_SEARCH, and error handling)."""

from types import SimpleNamespace
from unittest import mock

import pytest
from google.cloud import bigquery

from app import tools
from app.tools import find_similar_bugs


def _fake_embed_response(dim: int = 768) -> SimpleNamespace:
    return SimpleNamespace(
        embeddings=[SimpleNamespace(values=[0.01 * (i % 10) for i in range(dim)])]
    )


def test_empty_query_returns_no_similar_bugs_without_network_calls() -> None:
    """Blank queries return 'no similar bugs found' immediately."""
    with (
        mock.patch.object(tools.genai, "Client") as mock_genai,
        mock.patch.object(tools.bigquery, "Client") as mock_bq,
    ):
        result = find_similar_bugs("   ")

    assert "no similar bugs found" in result.lower()
    mock_genai.assert_not_called()
    mock_bq.assert_not_called()


def test_find_similar_bugs_embeds_and_executes_vector_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Embeds with text-embedding-004 in us-central1 and runs COSINE VECTOR_SEARCH top_k=3."""
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "test-proj")
    monkeypatch.setenv("BIGQUERY_DATASET", "code_assist_bugs")
    monkeypatch.setenv("BIGQUERY_TABLE", "known_bugs")
    monkeypatch.setenv("BIGQUERY_LOCATION", "us-central1")
    monkeypatch.setenv("EMBEDDING_MODEL", "text-embedding-004")

    fake_rows = [
        {
            "bug_id": "BUG-1001",
            "title": "FastAPI service returns 500 on startup after dependency bump",
            "description": "Pydantic v1 to v2 upgrade causes startup crash.",
            "resolution": "Migrate models to Pydantic v2 ConfigDict and call model_rebuild().",
            "distance": 0.1359,
        }
    ]

    with (
        mock.patch.object(tools.genai, "Client") as mock_genai_cls,
        mock.patch.object(tools.bigquery, "Client") as mock_bq_cls,
    ):
        mock_genai_instance = mock_genai_cls.return_value
        mock_genai_instance.models.embed_content.return_value = _fake_embed_response()

        mock_bq_instance = mock_bq_cls.return_value
        mock_bq_instance.project = "test-proj"
        mock_bq_instance.query.return_value.result.return_value = fake_rows

        output = find_similar_bugs(
            "FastAPI returns a 500 on startup after a dependency bump."
        )

    mock_genai_cls.assert_called_once_with(
        vertexai=True,
        project="test-proj",
        location="us-central1",
    )
    mock_genai_instance.models.embed_content.assert_called_once_with(
        model="text-embedding-004",
        contents="FastAPI returns a 500 on startup after a dependency bump.",
    )

    mock_bq_instance.query.assert_called_once()
    sql_arg, kwargs = (
        mock_bq_instance.query.call_args.args[0],
        mock_bq_instance.query.call_args.kwargs,
    )
    assert "VECTOR_SEARCH" in sql_arg
    assert "test-proj.code_assist_bugs.known_bugs" in sql_arg
    assert "description_embedding" in sql_arg
    assert "distance_type => 'COSINE'" in sql_arg
    assert "top_k => 3" in sql_arg
    assert "ORDER BY" in sql_arg and "distance ASC" in sql_arg

    job_config: bigquery.QueryJobConfig = kwargs["job_config"]
    assert len(job_config.query_parameters) == 1
    param = job_config.query_parameters[0]
    assert isinstance(param, bigquery.ArrayQueryParameter)
    assert param.name == "query_embedding"
    assert param.array_type == "FLOAT64"
    assert len(param.values) == 768

    assert "BUG-1001" in output
    assert "FastAPI service returns 500 on startup after dependency bump" in output
    assert "Pydantic v1 to v2 upgrade causes startup crash." in output
    assert "Migrate models to Pydantic v2 ConfigDict" in output
    assert "0.1359" in output


def test_find_similar_bugs_returns_clear_message_when_empty() -> None:
    """When BigQuery returns 0 rows, returns 'no similar bugs found'."""
    with (
        mock.patch.object(tools.genai, "Client") as mock_genai_cls,
        mock.patch.object(tools.bigquery, "Client") as mock_bq_cls,
    ):
        mock_genai_cls.return_value.models.embed_content.return_value = (
            _fake_embed_response()
        )
        mock_bq_cls.return_value.query.return_value.result.return_value = []

        output = find_similar_bugs("Some obscure error")

    assert "no similar bugs found" in output.lower()


def test_find_similar_bugs_degrades_gracefully_on_embedding_failure() -> None:
    """If the embedding service fails, returns a graceful message without raising."""
    with (
        mock.patch.object(tools.genai, "Client") as mock_genai_cls,
        mock.patch.object(tools.bigquery, "Client") as mock_bq_cls,
    ):
        mock_genai_cls.return_value.models.embed_content.side_effect = RuntimeError(
            "Vertex AI quota exceeded"
        )

        output = find_similar_bugs("FastAPI 500 error")

    assert "temporarily unavailable" in output.lower()
    mock_bq_cls.assert_not_called()


def test_find_similar_bugs_degrades_gracefully_on_bigquery_failure() -> None:
    """If BigQuery fails, returns a graceful message without raising."""
    with (
        mock.patch.object(tools.genai, "Client") as mock_genai_cls,
        mock.patch.object(tools.bigquery, "Client") as mock_bq_cls,
    ):
        mock_genai_cls.return_value.models.embed_content.return_value = (
            _fake_embed_response()
        )
        mock_bq_cls.return_value.query.side_effect = RuntimeError(
            "BigQuery service unavailable"
        )

        output = find_similar_bugs("FastAPI 500 error")

    assert "temporarily unavailable" in output.lower()
