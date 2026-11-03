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

"""Salesforce Files connector (2-legged OAuth / client credentials)."""

import io
import re

import requests
from pypdf import PdfReader

from docx import Document

# Default REST API version used to build the ``/services/data/vXX.X/`` paths.
_DEFAULT_API_VERSION = "v62.0"
_TIMEOUT_SECONDS = 10
# Downloads (file content) can be larger/slower than metadata calls.
_CONTENT_TIMEOUT_SECONDS = 30
# Default page size for search results.
_SEARCH_PAGE_SIZE = 25
# Only the top-K hits are downloaded + excerpted (bounds download cost/latency).
_ENRICH_TOP_K = 5
# Target length for the content excerpt used as a search snippet.
_EXCERPT_MAX_CHARS = 1500


def _extract_text(name: str, content: bytes) -> str:
    """Extracts plain text from downloaded file bytes, by file extension."""
    lower = name.lower()
    if lower.endswith(".docx"):
        document = Document(io.BytesIO(content))
        return "\n".join(p.text for p in document.paragraphs)
    if lower.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(content))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if lower.endswith((".txt", ".md")):
        return content.decode("utf-8", errors="ignore")
    return ""


def _build_excerpt(text: str, query: str, max_chars: int = _EXCERPT_MAX_CHARS) -> str:
    """Builds an excerpt of ``text`` centered on the first query-term match."""
    text = " ".join(text.split())
    if not text:
        return ""

    terms = [query, *query.split()]
    lowered = text.lower()
    idx = -1
    for term in terms:
        term = term.strip().lower()
        if term:
            idx = lowered.find(term)
            if idx != -1:
                break

    if idx == -1 or len(text) <= max_chars:
        excerpt = text[:max_chars]
        return excerpt + ("…" if len(text) > max_chars else "")

    start = max(0, idx - max_chars // 2)
    end = min(len(text), start + max_chars)
    excerpt = text[start:end]
    return ("…" if start > 0 else "") + excerpt + ("…" if end < len(text) else "")


def _escape_sosl(term: str) -> str:
    """Escapes SOSL reserved characters in a user-supplied search term."""
    return re.sub(r'([?&|!{}\[\]()^~*:\\"\'+\-])', r"\\\1", term)


def _build_sosl(query: str) -> str:
    """Builds a SOSL query returning the latest version of matching files."""
    returning = (
        "ContentVersion(Id, Title, FileExtension, ContentDocumentId "
        f"WHERE IsLatest = true LIMIT {_SEARCH_PAGE_SIZE})"
    )
    return f"FIND {{{_escape_sosl(query)}}} IN ALL FIELDS RETURNING {returning}"


def _file_name(title: str, extension: str) -> str:
    """Builds a file name (with extension) used to pick a text extractor."""
    title = title or "document"
    if extension and not title.lower().endswith(f".{extension.lower()}"):
        return f"{title}.{extension}"
    return title


def _raise_for_status(resp: requests.Response) -> None:
    """Like ``resp.raise_for_status()`` but includes the Salesforce error body."""
    if resp.status_code >= 400:
        raise requests.HTTPError(
            f"{resp.status_code} for {resp.url}: {resp.text}", response=resp
        )


class SalesforceClient:
    """Connector to search Salesforce Files via client credentials."""

    def __init__(
        self,
        domain: str,
        client_id: str,
        client_secret: str,
        api_version: str | None = None,
    ):
        # Accept either a bare host or a full URL for the org's My Domain.
        self.domain = domain.replace("https://", "").replace("http://", "").strip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.api_version = api_version or _DEFAULT_API_VERSION

    def authenticate(self) -> dict:
        """Retrieves an app access token using the client-credentials (2LO) grant."""
        resp = requests.post(
            f"https://{self.domain}/services/oauth2/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            },
            timeout=_TIMEOUT_SECONDS,
        )

        _raise_for_status(resp)
        return resp.json()

    def download_version_text(
        self, access_token: str, instance_url: str, version_id: str, name: str
    ) -> str:
        """Downloads a file version's bytes and extracts plain text."""
        resp = requests.get(
            f"{instance_url}/services/data/{self.api_version}"
            f"/sobjects/ContentVersion/{version_id}/VersionData",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=_CONTENT_TIMEOUT_SECONDS,
        )
        _raise_for_status(resp)
        return _extract_text(name, resp.content)

    def search_files(self, access_token: str, instance_url: str, query: str) -> list:
        """Searches Salesforce Files (ContentVersion) via SOSL full-text search."""
        resp = requests.get(
            f"{instance_url}/services/data/{self.api_version}/search",
            headers={"Authorization": f"Bearer {access_token}"},
            params={"q": _build_sosl(query)},
            timeout=_TIMEOUT_SECONDS,
        )
        _raise_for_status(resp)

        documents = []
        for i, record in enumerate(resp.json().get("searchRecords", [])):
            version_id = record.get("Id")
            document_id = record.get("ContentDocumentId")
            name = _file_name(record.get("Title"), record.get("FileExtension"))
            snippet = ""
            # Only download + excerpt the top hits to bound latency/cost.
            if i < _ENRICH_TOP_K and version_id:
                try:
                    text = self.download_version_text(
                        access_token, instance_url, version_id, name
                    )
                    snippet = _build_excerpt(text, query)
                except Exception:
                    snippet = ""
            documents.append(
                {
                    "name": name,
                    "url": (
                        f"{instance_url}/lightning/r/ContentDocument/{document_id}/view"
                        if document_id
                        else instance_url
                    ),
                    "snippet": snippet,
                }
            )
        return documents
