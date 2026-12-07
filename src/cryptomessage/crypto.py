"""Message encryption built on the vetted ``cryptography`` library.

Scheme (version 1):

* Every user owns a long-term **X25519** key pair. The public key is published
  to the relay; the private key never leaves the user's machine.
* Two users derive the same 32-byte *conversation key* with an X25519
  Diffie-Hellman exchange followed by **HKDF-SHA256**, bound to both usernames.
  Both sides can therefore decrypt the whole conversation, including their own
  sent messages, without storing any plaintext on the relay.
* Each message is sealed with **AES-256-GCM** under a fresh random 96-bit nonce.
  The sender, recipient and message id are passed as associated data, so a
  ciphertext cannot be replayed under another path or attributed to someone
  else without detection.
"""

from __future__ import annotations

import base64
import hashlib
import os
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

SCHEME_VERSION = 1
_NONCE_SIZE = 12
_HKDF_INFO = b"cryptomessage/v1/conversation-key"


class DecryptionError(ValueError):
    """Raised when a ciphertext is malformed, tampered with or uses the wrong key."""


def _b64encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _b64decode(text: str) -> bytes:
    if not isinstance(text, str):
        raise DecryptionError("Expected base64 text")
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError) as exc:
        raise DecryptionError("Invalid base64 data") from exc


@dataclass(frozen=True)
class Identity:
    """A user's long-term X25519 key pair."""

    private_key: X25519PrivateKey

    @classmethod
    def generate(cls) -> Identity:
        return cls(X25519PrivateKey.generate())

    @classmethod
    def from_private_bytes(cls, data: bytes) -> Identity:
        return cls(X25519PrivateKey.from_private_bytes(data))

    def private_bytes(self) -> bytes:
        return self.private_key.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )

    @property
    def public_key_b64(self) -> str:
        """Public key as base64 text, the form published on the relay."""
        return encode_public_key(self.private_key.public_key())


def encode_public_key(public_key: X25519PublicKey) -> str:
    raw = public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return _b64encode(raw)


def decode_public_key(text: str) -> X25519PublicKey:
    raw = _b64decode(text)
    if len(raw) != 32:
        raise DecryptionError("An X25519 public key is 32 bytes long")
    return X25519PublicKey.from_public_bytes(raw)


def fingerprint(public_key_b64: str) -> str:
    """Short human-comparable fingerprint of a public key (e.g. ``3f2a 91c0 ...``)."""
    digest = hashlib.sha256(_b64decode(public_key_b64)).hexdigest()[:20]
    return " ".join(digest[i : i + 4] for i in range(0, len(digest), 4))


def conversation_key(me: Identity, my_name: str, peer_public_b64: str, peer_name: str) -> bytes:
    """Derive the symmetric key shared by ``my_name`` and ``peer_name``.

    The result is identical on both sides: the usernames are sorted before being
    mixed into the HKDF salt.
    """
    shared_secret = me.private_key.exchange(decode_public_key(peer_public_b64))
    first, second = sorted((my_name, peer_name))
    salt = f"{first}\x00{second}".encode()
    hkdf = HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=_HKDF_INFO)
    return hkdf.derive(shared_secret)


def encrypt(key: bytes, plaintext: bytes, associated_data: bytes) -> str:
    """Encrypt with AES-256-GCM; returns base64(nonce || ciphertext || tag)."""
    nonce = os.urandom(_NONCE_SIZE)
    return _b64encode(nonce + AESGCM(key).encrypt(nonce, plaintext, associated_data))


def decrypt(key: bytes, token: str, associated_data: bytes) -> bytes:
    """Inverse of :func:`encrypt`; raises :class:`DecryptionError` on any failure."""
    blob = _b64decode(token)
    if len(blob) < _NONCE_SIZE + 16:
        raise DecryptionError("Ciphertext too short")
    try:
        return AESGCM(key).decrypt(blob[:_NONCE_SIZE], blob[_NONCE_SIZE:], associated_data)
    except InvalidTag as exc:
        raise DecryptionError("Authentication failed (wrong key or tampered message)") from exc
