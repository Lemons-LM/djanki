"""Engine-neutral conformance suite for the v1 search contract.

The canonical corpus and query cases live in ``contracts/search-v1.json`` so a
Rust indexer/query service can run exactly the same suite. This module defines
the backend protocol, the checked-in contract loader and the conformance
checker; the database-backed adapter lives in :mod:`apps.search.backends`.

The v1 contract fixes result shape and matching semantics, not ranking: an
implementation may order results by relevance without breaking conformance.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

CONTRACT_NAME = "search"
CONTRACT_VERSION = 1
"""Version of the checked-in search contract. Bump it for breaking changes."""

DEFAULT_LIMIT = 20
"""Default number of hits returned by a query."""

MAX_LIMIT = 100
"""Upper bound an implementation may clamp ``limit`` to."""

CASES_PATH = Path(__file__).parent / "contracts" / "search-v1.json"
"""Path to the canonical v1 conformance cases."""


@dataclass(frozen=True)
class IndexDocument:
    """One searchable document as delivered to an indexer."""

    title: str
    text: str
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SearchHit:
    """One query result, independent of the storage engine."""

    page_id: int
    revision_id: int
    title: str
    snippet: str


class SearchBackend(Protocol):
    """The v1 search backend contract every implementation must satisfy."""

    def reset(self) -> None:
        """Remove every document indexed by this backend instance."""
        ...

    def index(self, document: IndexDocument) -> int:
        """Index one document and return its stable page id."""
        ...

    def search(self, query: str, *, limit: int = DEFAULT_LIMIT, offset: int = 0) -> list[SearchHit]:
        """Return hits for ``query``, at most ``limit``, starting at ``offset``."""
        ...


@dataclass(frozen=True)
class CorpusEntry:
    """One document in the conformance corpus."""

    key: str
    document: IndexDocument


@dataclass(frozen=True)
class QueryCase:
    """One query and the documents it must return."""

    name: str
    query: str
    expected_keys: list[str] | None = None
    max_results: int | None = None
    snippet_contains_query: bool = False
    limit: int = DEFAULT_LIMIT
    offset: int = 0


@dataclass(frozen=True)
class SearchContract:
    """The parsed checked-in search contract."""

    corpus: list[CorpusEntry]
    cases: list[QueryCase]


def load_search_contract(path: Path = CASES_PATH) -> SearchContract:
    """Load and validate the checked-in search contract.

    Raises:
        ValueError: If the file names another contract or version, or a corpus
            entry is missing a required field.
    """
    payload: Any = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("contract") != CONTRACT_NAME:
        raise ValueError(f"expected contract {CONTRACT_NAME!r}, got {payload.get('contract')!r}")
    if payload.get("version") != CONTRACT_VERSION:
        raise ValueError(
            f"expected contract version {CONTRACT_VERSION}, got {payload.get('version')!r}"
        )

    corpus = [
        CorpusEntry(
            key=raw["key"],
            document=IndexDocument(
                title=raw["title"],
                text=raw["text"],
                properties=dict(raw.get("properties", {})),
            ),
        )
        for raw in payload["corpus"]
    ]
    cases = [
        QueryCase(
            name=raw["name"],
            query=raw["query"],
            expected_keys=list(raw["expected_keys"]) if "expected_keys" in raw else None,
            max_results=raw.get("max_results"),
            snippet_contains_query=bool(raw.get("snippet_contains_query", False)),
            limit=int(raw.get("limit", DEFAULT_LIMIT)),
            offset=int(raw.get("offset", 0)),
        )
        for raw in payload["cases"]
    ]
    return SearchContract(corpus=corpus, cases=cases)


def check_search_conformance(
    backend: SearchBackend, contract: SearchContract | None = None
) -> list[str]:
    """Index the corpus and run every query case against ``backend``.

    Returns:
        Human-readable failure lines. An empty list means the backend satisfies
        the v1 contract.
    """
    resolved = load_search_contract() if contract is None else contract
    backend.reset()
    page_ids = {entry.key: backend.index(entry.document) for entry in resolved.corpus}
    key_by_page_id = {page_id: key for key, page_id in page_ids.items()}

    failures: list[str] = []
    for case in resolved.cases:
        try:
            hits = backend.search(case.query, limit=case.limit, offset=case.offset)
        except Exception as exc:  # noqa: BLE001 - one bad case must not hide the rest
            failures.append(f"{case.name}: raised {type(exc).__name__}: {exc}")
            continue

        failures.extend(_check_hit_shape(case, hits))
        actual_keys = {key_by_page_id.get(hit.page_id, f"unknown:{hit.page_id}") for hit in hits}
        if case.expected_keys is not None and actual_keys != set(case.expected_keys):
            failures.append(
                f"{case.name}: keys {sorted(actual_keys)} != {sorted(case.expected_keys)}"
            )
        if case.max_results is not None and len(hits) > case.max_results:
            failures.append(f"{case.name}: returned {len(hits)} hits, limit is {case.max_results}")
        if case.snippet_contains_query and any(
            case.query.casefold() not in hit.snippet.casefold() for hit in hits
        ):
            failures.append(f"{case.name}: a snippet does not contain the query")
    return failures


def assert_search_conformance(
    backend: SearchBackend, contract: SearchContract | None = None
) -> None:
    """Assert that ``backend`` satisfies the v1 search contract.

    Raises:
        AssertionError: Listing every failure when the backend does not satisfy
            the contract.
    """
    failures = check_search_conformance(backend, contract)
    if failures:
        raise AssertionError("search conformance failures:\n" + "\n".join(failures))


def _check_hit_shape(case: QueryCase, hits: list[SearchHit]) -> list[str]:
    """Return shape violations for one case's hits."""
    failures: list[str] = []
    seen: set[int] = set()
    for hit in hits:
        if not isinstance(hit.page_id, int) or not isinstance(hit.revision_id, int):
            failures.append(f"{case.name}: hit ids must be integers")
        if not isinstance(hit.title, str) or not hit.title:
            failures.append(f"{case.name}: hit title must be a non-empty string")
        if not isinstance(hit.snippet, str) or not hit.snippet:
            failures.append(f"{case.name}: hit snippet must be a non-empty string")
        if hit.page_id in seen:
            failures.append(f"{case.name}: duplicate page_id {hit.page_id}")
        seen.add(hit.page_id)
    return failures
