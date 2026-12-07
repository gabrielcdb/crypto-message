import re

import pytest

from cryptomessage.client import (
    ChatError,
    ChatSession,
    InvalidUsernameError,
    KeyChangedError,
    UnknownUserError,
    UsernameTakenError,
    new_message_id,
    validate_username,
)
from cryptomessage.crypto import Identity


@pytest.mark.parametrize("name", ["", "a b", "x" * 25, "émile", "a/b", "a.b"])
def test_invalid_usernames(name):
    with pytest.raises(InvalidUsernameError):
        validate_username(name)


def test_message_ids_sort_by_time_and_do_not_collide(clock):
    now = clock()
    ids = {new_message_id(now) for _ in range(50)}
    assert len(ids) == 50
    assert re.fullmatch(r"20240131T120001000000Z-[0-9a-f]{6}", next(iter(ids)))


def test_first_login_registers_and_keeps_private_key_local(storage, keystore_factory):
    keystore = keystore_factory("alice")
    session = ChatSession.login(storage, keystore, "alice")
    assert storage.get("users/alice") == {"public_key": session.identity.public_key_b64}
    assert keystore.load_identity("alice").public_key_b64 == session.identity.public_key_b64
    # Logging in again from the same machine reuses the key.
    again = ChatSession.login(storage, keystore, "alice")
    assert again.identity.public_key_b64 == session.identity.public_key_b64


def test_username_owned_by_someone_else(storage, keystore_factory):
    ChatSession.login(storage, keystore_factory("alice"), "alice")
    with pytest.raises(UsernameTakenError):
        ChatSession.login(storage, keystore_factory("mallory"), "alice")


def test_add_contact_rules(storage, keystore_factory):
    alice = ChatSession.login(storage, keystore_factory("alice"), "alice")
    with pytest.raises(UnknownUserError):
        alice.add_contact("bob")
    with pytest.raises(ChatError):
        alice.add_contact("alice")
    ChatSession.login(storage, keystore_factory("bob"), "bob")
    alice.add_contact("bob")
    assert alice.contacts() == ["bob"]


def test_send_validation(storage, keystore_factory):
    alice = ChatSession.login(storage, keystore_factory("alice"), "alice")
    ChatSession.login(storage, keystore_factory("bob"), "bob")
    with pytest.raises(ChatError):
        alice.send("bob", "   ")
    with pytest.raises(ChatError):
        alice.send("bob", "x" * 5000)
    with pytest.raises(UnknownUserError):
        alice.send("carol", "hi")


def test_changed_public_key_is_refused(storage, keystore_factory, clock):
    alice = ChatSession.login(storage, keystore_factory("alice"), "alice", clock)
    ChatSession.login(storage, keystore_factory("bob"), "bob")
    alice.send("bob", "hello")
    storage.set("users/bob/public_key", Identity.generate().public_key_b64)
    fresh = ChatSession.login(storage, keystore_factory("alice"), "alice", clock)
    with pytest.raises(KeyChangedError):
        fresh.conversation("bob")


def test_tampered_or_garbage_records_are_skipped(storage, keystore_factory, clock):
    alice = ChatSession.login(storage, keystore_factory("alice"), "alice", clock)
    bob = ChatSession.login(storage, keystore_factory("bob"), "bob", clock)
    sent = alice.send("bob", "real")
    other = alice.send("bob", "moved")
    # Replay a valid ciphertext under another id: the associated data no longer matches.
    record = storage.get(f"messages/alice/bob/{other.msg_id}")
    storage.set("messages/alice/bob/20990101T000000000000Z-ffffff", record)
    storage.set("messages/alice/bob/garbage", {"ciphertext": 42})
    storage.set("messages/alice/bob/nonsense", "text")
    texts = [m.text for m in bob.conversation("alice")]
    assert texts == [sent.text, other.text]
