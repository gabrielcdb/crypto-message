"""Optional round trip against a real Firebase Realtime Database.

Run with: CRYPTOMESSAGE_FIREBASE_URL=https://<db>.firebaseio.com pytest -m network
"""

import os
import secrets

import pytest

from cryptomessage.storage import FirebaseStorage

pytestmark = pytest.mark.network


def test_firebase_round_trip():
    url = os.environ.get("CRYPTOMESSAGE_FIREBASE_URL")
    if not url:
        pytest.skip("CRYPTOMESSAGE_FIREBASE_URL is not set")
    db = FirebaseStorage(url, os.environ.get("CRYPTOMESSAGE_FIREBASE_AUTH"))
    path = f"tests/{secrets.token_hex(8)}"
    db.set(path, {"hello": "world"})
    try:
        assert db.get(path) == {"hello": "world"}
    finally:
        db.set(path, None)
    assert db.get(path) is None
