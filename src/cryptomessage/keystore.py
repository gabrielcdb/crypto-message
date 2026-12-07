"""Local storage of private keys and pinned contact keys.

Private keys only ever live on the user's machine (the original version uploaded
them to the database). Contact public keys are pinned on first use (TOFU): if a
contact's published key later changes, the client refuses to talk to it.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

from .crypto import Identity


def default_data_dir() -> Path:
    """``$CRYPTOMESSAGE_HOME`` or ``~/.cryptomessage``."""
    env = os.environ.get("CRYPTOMESSAGE_HOME")
    return Path(env) if env else Path.home() / ".cryptomessage"


class KeyStore:
    """Files under ``<root>/keys/<user>.key`` and ``<root>/contacts/<user>.json``."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    def _key_path(self, username: str) -> Path:
        return self.root / "keys" / f"{username}.key"

    def _contacts_path(self, username: str) -> Path:
        return self.root / "contacts" / f"{username}.json"

    def load_identity(self, username: str) -> Identity | None:
        path = self._key_path(username)
        if not path.exists():
            return None
        return Identity.from_private_bytes(base64.b64decode(path.read_text().strip()))

    def save_identity(self, username: str, identity: Identity) -> None:
        path = self._key_path(username)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(base64.b64encode(identity.private_bytes()).decode("ascii") + "\n")
        if os.name == "posix":
            path.chmod(0o600)

    def pinned_keys(self, username: str) -> dict[str, str]:
        path = self._contacts_path(username)
        return json.loads(path.read_text()) if path.exists() else {}

    def pin_key(self, username: str, contact: str, public_key_b64: str) -> None:
        pins = self.pinned_keys(username)
        pins[contact] = public_key_b64
        path = self._contacts_path(username)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(pins, indent=2, sort_keys=True))
