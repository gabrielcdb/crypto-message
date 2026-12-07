import pytest

from cryptomessage import crypto


def test_both_sides_derive_the_same_conversation_key():
    alice, bob = crypto.Identity.generate(), crypto.Identity.generate()
    k1 = crypto.conversation_key(alice, "alice", bob.public_key_b64, "bob")
    k2 = crypto.conversation_key(bob, "bob", alice.public_key_b64, "alice")
    assert k1 == k2
    assert len(k1) == 32


def test_conversation_key_is_bound_to_usernames():
    alice, bob = crypto.Identity.generate(), crypto.Identity.generate()
    k1 = crypto.conversation_key(alice, "alice", bob.public_key_b64, "bob")
    k2 = crypto.conversation_key(alice, "alice", bob.public_key_b64, "mallory")
    assert k1 != k2


def test_encrypt_round_trip_and_random_nonce():
    key = bytes(range(32))
    a = crypto.encrypt(key, "héllo €".encode(), b"ad")
    b = crypto.encrypt(key, "héllo €".encode(), b"ad")
    assert a != b
    assert crypto.decrypt(key, a, b"ad").decode() == "héllo €"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda key, token, ad: (bytes(32), token, ad),  # wrong key
        lambda key, token, ad: (key, token, b"other"),  # wrong associated data
        lambda key, token, ad: (key, token[:-4] + "AAAA", ad),  # tampered tag
        lambda key, token, ad: (key, "not base64!", ad),
        lambda key, token, ad: (key, "AAAA", ad),  # too short
    ],
)
def test_decrypt_rejects_bad_input(mutate):
    key = bytes(range(32))
    token = crypto.encrypt(key, b"secret", b"ad")
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt(*mutate(key, token, b"ad"))


def test_identity_serialization_round_trip():
    identity = crypto.Identity.generate()
    restored = crypto.Identity.from_private_bytes(identity.private_bytes())
    assert restored.public_key_b64 == identity.public_key_b64


def test_fingerprint_format_and_bad_public_key():
    fp = crypto.fingerprint(crypto.Identity.generate().public_key_b64)
    assert len(fp.split()) == 5
    with pytest.raises(crypto.DecryptionError):
        crypto.decode_public_key("AAAA")
