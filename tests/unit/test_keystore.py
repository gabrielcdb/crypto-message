from cryptomessage.crypto import Identity
from cryptomessage.keystore import KeyStore, default_data_dir


def test_identity_round_trip(tmp_path):
    store = KeyStore(tmp_path)
    assert store.load_identity("alice") is None
    identity = Identity.generate()
    store.save_identity("alice", identity)
    assert store.load_identity("alice").public_key_b64 == identity.public_key_b64


def test_pins(tmp_path):
    store = KeyStore(tmp_path)
    assert store.pinned_keys("alice") == {}
    store.pin_key("alice", "bob", "KEY")
    assert store.pinned_keys("alice") == {"bob": "KEY"}


def test_default_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("CRYPTOMESSAGE_HOME", str(tmp_path))
    assert default_data_dir() == tmp_path
    monkeypatch.delenv("CRYPTOMESSAGE_HOME")
    assert default_data_dir().name == ".cryptomessage"
