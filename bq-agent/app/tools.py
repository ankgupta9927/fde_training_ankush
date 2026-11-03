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

"""BigQuery semantic search tool over the internal bug database."""

from __future__ import annotations

import logging
import os

from google import genai
from google.cloud import bigquery

logger = logging.getLogger(__name__)

DEFAULT_DATASET = "code_assist_bugs"
DEFAULT_TABLE = "known_bugs"
DEFAULT_EMBEDDING_MODEL = "text-embedding-004"
DEFAULT_EMBEDDING_LOCATION = "us-central1"
DEFAULT_TOP_K = 3


def _embed_query(
    query: str,
    *,
    project: str | None = None,
    location: str = DEFAULT_EMBEDDING_LOCATION,
    model: str = DEFAULT_EMBEDDING_MODEL,
) -> list[float]:
    """Embed a search query using Vertex AI text-embedding-004."""
    client = genai.Client(
        vertexai=True,
        project=project,
        location=location,
    )
    response = client.models.embed_content(
        model=model,
        contents=query,
    )
    if not response.embeddings or not response.embeddings[0].values:
        raise ValueError("Embedding model returned an empty embedding vector.")
    return [float(v) for v in response.embeddings[0].values]


def find_similar_bugs(query: str) -> str:
    """Search the internal BigQuery bug database for similar past engineering incidents.

    Embeds the free-text problem description with ``text-embedding-004`` in
    ``us-central1`` and runs a read-only BigQuery ``VECTOR_SEARCH`` over
    ``code_assist_bugs.known_bugs.description_embedding`` using cosine distance
    (``top_k => 3``), ordered by ascending distance.

    Args:
        query: A free-text software problem description (exception, key
            stack-trace terms, language/framework, or symptom).

    Returns:
        Formatted matching incidents including ``bug_id``, ``title``,
        ``description``, ``resolution``, and cosine ``distance``, a clear
        "No similar bugs found." message when no matches are returned, or a
        graceful degradation message if the embedding service or BigQuery is
        temporarily unavailable.
    """
    if not query or not query.strip():
        return "No similar bugs found (query was empty)."

    project = os.environ.get("BIGQUERY_PROJECT") or os.environ.get(
        "GOOGLE_CLOUD_PROJECT"
    )
    dataset = os.environ.get("BIGQUERY_DATASET", DEFAULT_DATASET)
    table = os.environ.get("BIGQUERY_TABLE", DEFAULT_TABLE)
    embedding_location = os.environ.get(
        "EMBEDDING_LOCATION",
        os.environ.get("BIGQUERY_LOCATION", DEFAULT_EMBEDDING_LOCATION),
    )
    embedding_model = os.environ.get("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)

    try:
        query_vector = _embed_query(
            query.strip(),
            project=project,
            location=embedding_location,
            model=embedding_model,
        )
    except Exception as exc:
        logger.warning("Failed to embed bug search query: %s", exc)
        return (
            "Bug database semantic search is temporarily unavailable: "
            f"failed to generate query embedding ({type(exc).__name__}: {exc})."
        )

    try:
        bq_client = bigquery.Client(project=project) if project else bigquery.Client()
        resolved_project = project or bq_client.project
        table_ref = (
            f"{resolved_project}.{dataset}.{table}"
            if resolved_project
            else f"{dataset}.{table}"
        )

        sql = f"""
            SELECT
                base.bug_id AS bug_id,
                base.title AS title,
                base.description AS description,
                base.resolution AS resolution,
                distance
            FROM
                VECTOR_SEARCH(
                    TABLE `{table_ref}`,
                    'description_embedding',
                    (SELECT @query_embedding AS description_embedding),
                    distance_type => 'COSINE',
                    top_k => {DEFAULT_TOP_K}
                )
            ORDER BY
                distance ASC
        """
        job_config = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ArrayQueryParameter(
                    "query_embedding", "FLOAT64", query_vector
                ),
            ]
        )
        rows = list(bq_client.query(sql, job_config=job_config).result())
    except Exception as exc:
        logger.warning("BigQuery VECTOR_SEARCH failed: %s", exc)
        return (
            "Bug database search is temporarily unavailable: "
            f"BigQuery query failed ({type(exc).__name__}: {exc})."
        )

    if not rows:
        return "No similar bugs found in the internal bug database."

    formatted_matches: list[str] = []
    for row in rows:
        bug_id = row["bug_id"] if isinstance(row, dict) else getattr(row, "bug_id", "")
        title = row["title"] if isinstance(row, dict) else getattr(row, "title", "")
        description = (
            row["description"]
            if isinstance(row, dict)
            else getattr(row, "description", "")
        )
        resolution = (
            row["resolution"]
            if isinstance(row, dict)
            else getattr(row, "resolution", "")
        )
        distance = (
            row["distance"] if isinstance(row, dict) else getattr(row, "distance", 0.0)
        )
        formatted_matches.append(
            f"- bug_id: {bug_id}\n"
            f"  title: {title}\n"
            f"  cosine_distance: {float(distance):.4f}\n"
            f"  description: {description}\n"
            f"  resolution: {resolution}"
        )

    return "Similar bugs found:\n\n" + "\n\n".join(formatted_matches)
