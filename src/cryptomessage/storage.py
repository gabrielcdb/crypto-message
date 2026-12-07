"""Tiny key/value tree storage used as the message relay.

The app only needs two operations on a JSON tree addressed by slash-separated
paths: read a subtree and write a value. Two backends implement them:

* :class:`FirebaseStorage` talks to a Firebase Realtime Database through its
  plain REST API (``GET``/``PUT`` on ``<url>/<path>.json``).
* :class:`MemoryStorage` keeps the tree in a dict; it is used by the tests and by
  ``--backend memory`` to try the UI offline.
"""

from __future__ import annotations

import copy
import threading
from typing import Any, Protocol

import requests

# Characters Firebase forbids in keys.
_FORBIDDEN_KEY_CHARS = set(".$#[]/")


class StorageError(RuntimeError):
    """Raised when the backend cannot be reached or rejects a request."""


def split_path(path: str) -> list[str]:
    """Split ``"a/b/c"`` into its segments, validating each one."""
    segments = [segment for segment in path.strip("/").split("/") if segment]
    for segment in segments:
        if any(char in _FORBIDDEN_KEY_CHARS for char in segment) or not segment.isprintable():
            raise ValueError(f"Invalid storage key: {segment!r}")
    return segments


class Storage(Protocol):
    """Minimal JSON-tree storage interface."""

    def get(self, path: str) -> Any:
        """Return the value at ``path`` (``None`` if absent)."""

    def set(self, path: str, value: Any) -> None:
        """Replace the value at ``path`` (``None`` deletes it)."""


class MemoryStorage:
    """Thread-safe in-memory JSON tree with Firebase-like semantics."""

    def __init__(self) -> None:
        self._root: dict[str, Any] = {}
        self._lock = threading.Lock()

    def get(self, path: str) -> Any:
        node: Any = self._root
        with self._lock:
            for segment in split_path(path):
                if not isinstance(node, dict) or segment not in node:
                    return None
                node = node[segment]
            return copy.deepcopy(node) if node != {} else None

    def set(self, path: str, value: Any) -> None:
        segments = split_path(path)
        if not segments:
            raise ValueError("Refusing to overwrite the storage root")
        with self._lock:
            node = self._root
            for segment in segments[:-1]:
                child = node.get(segment)
                if not isinstance(child, dict):
                    child = node[segment] = {}
                node = child
            if value is None:
                node.pop(segments[-1], None)
            else:
                node[segments[-1]] = copy.deepcopy(value)


class FirebaseStorage:
    """Firebase Realtime Database accessed through its REST API."""

    def __init__(
        self,
        url: str,
        auth_token: str | None = None,
        session: requests.Session | None = None,
        timeout: float = 10.0,
    ) -> None:
        if not url.startswith("https://"):
            raise ValueError("The Firebase database URL must start with https://")
        self._base = url.rstrip("/")
        self._auth = auth_token
        self._session = session or requests.Session()
        self._timeout = timeout

    def _url(self, path: str) -> str:
        return f"{self._base}/{'/'.join(split_path(path))}.json"

    def _params(self) -> dict[str, str]:
        return {"auth": self._auth} if self._auth else {}

    def get(self, path: str) -> Any:
        url = self._url(path)
        try:
            response = self._session.get(url, params=self._params(), timeout=self._timeout)
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            raise StorageError(f"GET {path} failed: {exc}") from exc

    def set(self, path: str, value: Any) -> None:
        if not split_path(path):
            raise ValueError("Refusing to overwrite the storage root")
        url = self._url(path)
        try:
            if value is None:
                response = self._session.delete(url, params=self._params(), timeout=self._timeout)
            else:
                response = self._session.put(
                    url, json=value, params=self._params(), timeout=self._timeout
                )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise StorageError(f"PUT {path} failed: {exc}") from exc
