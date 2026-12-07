"""Chat logic, independent from the UI.

Relay layout (all values are JSON)::

    users/<name>/public_key                -> base64 X25519 public key
    users/<name>/contacts/<other>          -> true
    messages/<sender>/<recipient>/<msg_id> -> {"ciphertext": base64}

The ciphertext holds ``{"text": ..., "sent_at": ...}``; the relay only ever sees
usernames, message ids (which start with a UTC timestamp) and ciphertext.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from . import crypto
from .keystore import KeyStore
from .storage import Storage

log = logging.getLogger(__name__)

USERNAME_PATTERN = re.compile(r"[A-Za-z0-9]{1,24}")
MAX_MESSAGE_LENGTH = 2000


class ChatError(Exception):
    """User-facing error (shown in the UI status line)."""


class InvalidUsernameError(ChatError):
    pass


class UsernameTakenError(ChatError):
    pass


class UnknownUserError(ChatError):
    pass


class KeyChangedError(ChatError):
    pass


def validate_username(name: str) -> str:
    if not USERNAME_PATTERN.fullmatch(name):
        raise InvalidUsernameError("Usernames are 1-24 letters or digits")
    return name


def new_message_id(now: datetime) -> str:
    """Sortable, collision-resistant id such as ``20240131T235959123456Z-1a2b3c``."""
    return f"{now:%Y%m%dT%H%M%S%f}Z-{secrets.token_hex(3)}"


@dataclass(frozen=True)
class Message:
    msg_id: str
    sender: str
    recipient: str
    text: str
    sent_at: datetime

    def sort_key(self) -> tuple[datetime, str]:
        return (self.sent_at, self.msg_id)


def _associated_data(sender: str, recipient: str, msg_id: str) -> bytes:
    return f"cryptomessage/v{crypto.SCHEME_VERSION}|{sender}|{recipient}|{msg_id}".encode()


class ChatSession:
    """A logged-in user: manages contacts and encrypted conversations."""

    def __init__(
        self,
        storage: Storage,
        keystore: KeyStore,
        username: str,
        identity: crypto.Identity,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.storage = storage
        self.keystore = keystore
        self.username = username
        self.identity = identity
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._keys: dict[str, bytes] = {}

    # ----------------------------------------------------------------- login
    @classmethod
    def login(
        cls,
        storage: Storage,
        keystore: KeyStore,
        username: str,
        clock: Callable[[], datetime] | None = None,
    ) -> ChatSession:
        """Log in, registering the user on first use.

        A username is owned by whoever holds its private key: logging in as an
        existing user requires the matching key in the local key store.
        """
        validate_username(username)
        published = storage.get(f"users/{username}/public_key")
        identity = keystore.load_identity(username)
        if published is None:
            if identity is None:
                identity = crypto.Identity.generate()
                keystore.save_identity(username, identity)
            storage.set(f"users/{username}/public_key", identity.public_key_b64)
            log.info("Registered new user %s", username)
        elif identity is None or identity.public_key_b64 != published:
            raise UsernameTakenError(f"'{username}' is taken (no matching key on this computer)")
        return cls(storage, keystore, username, identity, clock)

    # -------------------------------------------------------------- contacts
    def contacts(self) -> list[str]:
        contacts = self.storage.get(f"users/{self.username}/contacts")
        if not isinstance(contacts, dict):
            return []
        return sorted(name for name in contacts if USERNAME_PATTERN.fullmatch(name))

    def add_contact(self, name: str) -> None:
        validate_username(name)
        if name == self.username:
            raise ChatError("You cannot add yourself")
        if self.storage.get(f"users/{name}/public_key") is None:
            raise UnknownUserError(f"No user named '{name}'")
        self.storage.set(f"users/{self.username}/contacts/{name}", True)

    def fingerprint(self, name: str) -> str:
        return crypto.fingerprint(self._peer_public_key(name))

    def _peer_public_key(self, name: str) -> str:
        published = self.storage.get(f"users/{name}/public_key")
        if not isinstance(published, str):
            raise UnknownUserError(f"No user named '{name}'")
        pinned = self.keystore.pinned_keys(self.username).get(name)
        if pinned is None:
            self.keystore.pin_key(self.username, name, published)
        elif pinned != published:
            raise KeyChangedError(f"The key of '{name}' changed: refusing to talk to it")
        return published

    def _conversation_key(self, peer: str) -> bytes:
        if peer not in self._keys:
            self._keys[peer] = crypto.conversation_key(
                self.identity, self.username, self._peer_public_key(peer), peer
            )
        return self._keys[peer]

    # -------------------------------------------------------------- messages
    def send(self, peer: str, text: str) -> Message:
        text = text.strip()
        if not text:
            raise ChatError("Empty message")
        if len(text) > MAX_MESSAGE_LENGTH:
            raise ChatError(f"Messages are limited to {MAX_MESSAGE_LENGTH} characters")
        validate_username(peer)
        key = self._conversation_key(peer)
        now = self._clock()
        msg_id = new_message_id(now)
        payload = json.dumps({"text": text, "sent_at": now.isoformat()}).encode()
        token = crypto.encrypt(key, payload, _associated_data(self.username, peer, msg_id))
        # Make the conversation show up on the other side without a manual "add".
        self.storage.set(f"users/{peer}/contacts/{self.username}", True)
        self.storage.set(f"users/{self.username}/contacts/{peer}", True)
        self.storage.set(f"messages/{self.username}/{peer}/{msg_id}", {"ciphertext": token})
        return Message(msg_id, self.username, peer, text, now)

    def conversation(self, peer: str) -> list[Message]:
        """All decryptable messages exchanged with ``peer``, oldest first."""
        key = self._conversation_key(peer)
        messages = [
            *self._read_direction(key, self.username, peer),
            *self._read_direction(key, peer, self.username),
        ]
        return sorted(messages, key=Message.sort_key)

    def _read_direction(self, key: bytes, sender: str, recipient: str) -> list[Message]:
        records = self.storage.get(f"messages/{sender}/{recipient}")
        if not isinstance(records, dict):
            return []
        messages = []
        for msg_id, record in records.items():
            try:
                token = record["ciphertext"]
                plain = crypto.decrypt(key, token, _associated_data(sender, recipient, msg_id))
                payload = json.loads(plain)
                sent_at = datetime.fromisoformat(payload["sent_at"])
                text = payload["text"]
                if not isinstance(text, str) or sent_at.tzinfo is None:
                    raise ValueError("Malformed payload")
                messages.append(Message(msg_id, sender, recipient, text, sent_at))
            except (crypto.DecryptionError, KeyError, TypeError, ValueError) as exc:
                log.warning(
                    "Skipping unreadable message %s/%s/%s: %s", sender, recipient, msg_id, exc
                )
        return messages
