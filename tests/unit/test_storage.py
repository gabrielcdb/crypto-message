import pytest
import requests

from cryptomessage.storage import FirebaseStorage, StorageError, split_path


def test_split_path_validates_keys():
    assert split_path("/users/alice/") == ["users", "alice"]
    for bad in ("users/a.b", "users/a#", "users/a$b", "x/[y]"):
        with pytest.raises(ValueError):
            split_path(bad)


def test_memory_storage_tree_semantics(storage):
    assert storage.get("users/alice") is None
    storage.set("users/alice/public_key", "KEY")
    storage.set("users/alice/contacts/bob", True)
    assert storage.get("users/alice") == {"public_key": "KEY", "contacts": {"bob": True}}
    storage.set("users/alice/contacts/bob", None)
    assert storage.get("users/alice/contacts") is None
    with pytest.raises(ValueError):
        storage.set("", 1)


def test_memory_storage_returns_copies(storage):
    storage.set("a", {"b": [1]})
    value = storage.get("a")
    value["b"].append(2)
    assert storage.get("a") == {"b": [1]}


class FakeResponse:
    def __init__(self, payload=None, status=200):
        self.payload = payload
        self.status = status

    def raise_for_status(self):
        if self.status >= 400:
            raise requests.HTTPError(f"{self.status}")

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, response=None, exc=None):
        self.calls = []
        self.response = response or FakeResponse()
        self.exc = exc

    def _record(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if self.exc:
            raise self.exc
        return self.response

    def get(self, url, **kwargs):
        return self._record("GET", url, **kwargs)

    def put(self, url, **kwargs):
        return self._record("PUT", url, **kwargs)

    def delete(self, url, **kwargs):
        return self._record("DELETE", url, **kwargs)


def test_firebase_rest_calls():
    session = FakeSession(FakeResponse({"public_key": "K"}))
    db = FirebaseStorage("https://example.firebaseio.com/", "TOKEN", session=session)
    assert db.get("users/alice") == {"public_key": "K"}
    db.set("users/alice/public_key", "K")
    db.set("users/alice/contacts/bob", None)
    (m1, u1, k1), (m2, u2, k2), (m3, u3, _) = session.calls
    assert (m1, u1) == ("GET", "https://example.firebaseio.com/users/alice.json")
    assert k1["params"] == {"auth": "TOKEN"}
    assert (m2, u2, k2["json"]) == (
        "PUT",
        "https://example.firebaseio.com/users/alice/public_key.json",
        "K",
    )
    assert (m3, u3) == ("DELETE", "https://example.firebaseio.com/users/alice/contacts/bob.json")


def test_firebase_errors_are_wrapped():
    db = FirebaseStorage("https://x.firebaseio.com", session=FakeSession(FakeResponse(status=401)))
    with pytest.raises(StorageError):
        db.get("users")
    db = FirebaseStorage(
        "https://x.firebaseio.com", session=FakeSession(exc=requests.ConnectionError())
    )
    with pytest.raises(StorageError):
        db.set("users/a", 1)


def test_firebase_requires_https():
    with pytest.raises(ValueError):
        FirebaseStorage("http://insecure.example.com")
