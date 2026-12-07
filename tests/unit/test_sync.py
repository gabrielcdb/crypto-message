from cryptomessage.client import ChatSession
from cryptomessage.sync import SyncWorker


def test_step_sends_queued_messages_and_publishes_snapshot(storage, keystore_factory, clock):
    alice = ChatSession.login(storage, keystore_factory("alice"), "alice", clock)
    ChatSession.login(storage, keystore_factory("bob"), "bob", clock)
    worker = SyncWorker(alice)
    assert worker.send("nobody selected") is False
    worker.add_contact("bob")
    worker.select_peer("bob")
    assert worker.send("hi bob")
    assert worker.snapshot().pending == ("hi bob",)
    worker.step()
    snap = worker.snapshot()
    assert snap.contacts == ("bob",)
    assert [m.text for m in snap.messages] == ["hi bob"]
    assert snap.pending == ()
    assert snap.fingerprint
    assert snap.error == ""


def test_errors_are_reported_in_snapshot(storage, keystore_factory):
    alice = ChatSession.login(storage, keystore_factory("alice"), "alice")
    worker = SyncWorker(alice)
    worker.add_contact("ghost")
    worker.step()
    assert "ghost" in worker.snapshot().error
    worker.select_peer("ghost")
    worker.step()
    assert "ghost" in worker.snapshot().error
