"""Argon2id password hashing."""

from functools import lru_cache

from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

_hasher = PasswordHash((Argon2Hasher(),))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> tuple[bool, str | None]:
    """Return (matches, new_hash). new_hash is set when the stored hash uses old parameters."""
    return _hasher.verify_and_update(password, password_hash)


@lru_cache
def _dummy_hash() -> str:
    return hash_password("not-a-real-password")


def verify_against_dummy(password: str) -> None:
    """Spend the same time as a real check, so timing does not reveal which emails exist."""
    _hasher.verify(password, _dummy_hash())
