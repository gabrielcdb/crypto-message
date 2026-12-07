import pytest

from cryptomessage import knapsack


@pytest.mark.parametrize("message", ["", "a", "Hello world!", "crème brûlée", "100 € 🙂"])
def test_round_trip(message):
    public, private = knapsack.generate_keys()
    assert knapsack.decrypt(knapsack.encrypt(message, public), private) == message


def test_private_sequence_is_superincreasing_and_hidden():
    public, private = knapsack.generate_keys()
    total = 0
    for value in private.sequence:
        assert value > total
        total += value
    assert private.modulus > total
    assert list(public) != sorted(public)


def test_invalid_block_is_rejected():
    modulus = 2**32 + 10
    private = knapsack.KnapsackPrivateKey(tuple(2**i for i in range(32)), modulus, 3)
    # Maps to 2**32 + 5, larger than sum(sequence) = 2**32 - 1: not a valid subset sum.
    bad = (2**32 + 5) * 3 % modulus
    with pytest.raises(ValueError):
        knapsack.decrypt([bad], private)


def test_original_parameters_are_tiny():
    """Documented weakness: the whole private key fits in a few dozen bits."""
    _, private = knapsack.generate_keys()
    assert private.modulus.bit_length() < 80
