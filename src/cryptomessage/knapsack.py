"""Merkle-Hellman knapsack cipher -- EDUCATIONAL ONLY, NOT USED BY THE APP.

This is a cleaned-up version of the homemade cipher the first version of
CryptoMessage used. It is kept because it is a nice illustration of public-key
cryptography, but it is **broken**: Shamir (1982) showed how to recover an
equivalent private key from the public key in polynomial time, and lattice
reduction (LLL) attacks break it in practice. The parameters below are also far
too small. Never use it to protect real data; the app uses :mod:`cryptomessage.crypto`.

How it works:

1. The private key is a *superincreasing* sequence ``w`` (each element is larger
   than the sum of all previous ones), a modulus ``n > sum(w)`` and a multiplier
   ``a`` coprime with ``n``.
2. The public key is ``b_i = w_i * a mod n``: the superincreasing structure is
   hidden by the modular multiplication.
3. To encrypt a block of bits ``x``, sum the public elements whose bit is set:
   ``c = sum(x_i * b_i)``.
4. To decrypt, compute ``c * a^-1 mod n = sum(x_i * w_i)`` and solve this easy
   (superincreasing) subset-sum greedily from the largest element down.
"""

from __future__ import annotations

import math
import secrets
from dataclasses import dataclass

BLOCK_BYTES = 4
BLOCK_BITS = BLOCK_BYTES * 8


@dataclass(frozen=True)
class KnapsackPrivateKey:
    sequence: tuple[int, ...]
    modulus: int
    multiplier: int

    def public_key(self) -> tuple[int, ...]:
        return tuple(w * self.multiplier % self.modulus for w in self.sequence)


def generate_keys(growth: int = 5) -> tuple[tuple[int, ...], KnapsackPrivateKey]:
    """Return ``(public_key, private_key)`` with the original app's parameters."""
    sequence: list[int] = []
    for _ in range(BLOCK_BITS):
        sequence.append(sum(sequence) + 1 + secrets.randbelow(growth - 1))
    modulus = sum(sequence) + 1 + secrets.randbelow(999)
    multiplier = 0
    while math.gcd(multiplier, modulus) != 1:
        multiplier = 1 + secrets.randbelow(modulus - 1)
    private = KnapsackPrivateKey(tuple(sequence), modulus, multiplier)
    return private.public_key(), private


def encrypt(message: str, public_key: tuple[int, ...]) -> list[int]:
    """Encrypt the UTF-8 bytes of ``message`` block by block."""
    data = message.encode("utf-8")
    blocks = []
    for start in range(0, len(data), BLOCK_BYTES):
        chunk = data[start : start + BLOCK_BYTES].ljust(BLOCK_BYTES, b"\x00")
        bits = "".join(f"{byte:08b}" for byte in chunk)
        blocks.append(sum(b for bit, b in zip(bits, public_key, strict=True) if bit == "1"))
    return blocks


def decrypt(blocks: list[int], private_key: KnapsackPrivateKey) -> str:
    """Decrypt blocks produced by :func:`encrypt`."""
    inverse = pow(private_key.multiplier, -1, private_key.modulus)
    data = bytearray()
    for block in blocks:
        remainder = block * inverse % private_key.modulus
        bits = ["0"] * BLOCK_BITS
        for index in range(BLOCK_BITS - 1, -1, -1):
            if private_key.sequence[index] <= remainder:
                bits[index] = "1"
                remainder -= private_key.sequence[index]
        if remainder != 0:
            raise ValueError("Ciphertext block is not a valid knapsack sum")
        word = "".join(bits)
        data.extend(int(word[i : i + 8], 2) for i in range(0, BLOCK_BITS, 8))
    return bytes(data).rstrip(b"\x00").decode("utf-8")
