"""Two users exchanging encrypted messages through a shared in-memory relay."""

import json
import time

from cryptomessage.client import ChatSession
from cryptomessage.crypto import Identity, conversation_key, decrypt
from cryptomessage.sync import SyncWorker


def test_conversation_between_two_clients(storage, keystore_factory, clock):
    alice = ChatSession.login(storage, keystore_factory("alice"), "alice", clock)
    bob = ChatSession.login(storage, keystore_factory("bob"), "bob", clock)

    alice.add_contact("bob")
    alice.send("bob", "Hi Bob, this is secret")
    # Bob did not add Alice, but she shows up once she wrote to him.
    assert bob.contacts() == ["alice"]
    bob.send("alice", "Hi Alice! ✓")
    alice.send("bob", "Great")

    expected = [
        ("alice", "Hi Bob, this is secret"),
        ("bob", "Hi Alice! ✓"),
        ("alice", "Great"),
    ]
    assert [(m.sender, m.text) for m in alice.conversation("bob")] == expected
    assert [(m.sender, m.text) for m in bob.conversation("alice")] == expected
    assert alice.fingerprint("bob") == bob.fingerprint("bob")


def test_relay_never_sees_plaintext_or_private_keys(storage, keystore_factory, clock):
    alice = ChatSession.login(storage, keystore_factory("alice"), "alice", clock)
    ChatSession.login(storage, keystore_factory("bob"), "bob", clock)
    alice.send("bob", "attack at dawn")
    dump = json.dumps(storage.get(""))
    assert "attack at dawn" not in dump
    assert "private" not in dump

    # A third user with access to the whole relay cannot decrypt the message.
    eve = Identity.generate()
    ((msg_id, record),) = storage.get("messages/alice/bob").items()
    wrong_key = conversation_key(eve, "eve", storage.get("users/bob/public_key"), "bob")
    try:
        decrypt(wrong_key, record["ciphertext"], f"cryptomessage/v1|alice|bob|{msg_id}".encode())
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("eve decrypted the message")


def test_sync_workers_deliver_messages_in_background(storage, keystore_factory):
    alice = ChatSession.login(storage, keystore_factory("alice"), "alice")
    bob = ChatSession.login(storage, keystore_factory("bob"), "bob")
    workers = [SyncWorker(alice, 0.05), SyncWorker(bob, 0.05)]
    for worker in workers:
        worker.start()
    try:
        workers[0].select_peer("bob")
        workers[1].select_peer("alice")
        workers[0].send("ping")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            snapshot = workers[1].snapshot()
            if [m.text for m in snapshot.messages] == ["ping"] and snapshot.contacts:
                break
            time.sleep(0.02)
        assert [m.text for m in workers[1].snapshot().messages] == ["ping"]
        assert workers[1].snapshot().contacts == ("alice",)
    finally:
        for worker in workers:
            worker.stop()
    assert not any(worker.is_alive() for worker in workers)
