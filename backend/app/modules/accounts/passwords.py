"""One-way password hashing with scrypt from the standard library."""

import hashlib
import hmac
import secrets
import unicodedata
from threading import BoundedSemaphore

from app.core.errors import AppError

# OWASP's recommended minimum for 32 MB of memory per hash. Stored with each hash, so these can be
# raised later without breaking existing passwords.
_N, _R, _P = 2**15, 8, 3
_MAX_MEMORY = 64 * 1024 * 1024

# Hashing is slow on purpose. This caps the memory and processor time it can take at once, and
# refuses quickly instead of letting a queue block every other request.
_slots = BoundedSemaphore(4)
_MAX_WAIT_SECONDS = 2


class ServerBusy(AppError):
    status, code = 503, "server_busy"
    message = "We are very busy right now. Please try again in a moment."


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    # The same password can be encoded differently by different keyboards and devices.
    normalised = unicodedata.normalize("NFKC", password).encode()
    if not _slots.acquire(timeout=_MAX_WAIT_SECONDS):
        raise ServerBusy
    try:
        return hashlib.scrypt(normalised, salt=salt, n=n, r=r, p=p, maxmem=_MAX_MEMORY, dklen=32)
    finally:
        _slots.release()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, _N, _R, _P)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, n, r, p, salt, digest = stored.split("$")
    actual = _scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p))
    return hmac.compare_digest(actual, bytes.fromhex(digest))


# Checked when the email is unknown, so both cases take equally long.
UNKNOWN_USER_HASH = f"scrypt${_N}${_R}${_P}${'00' * 16}${'00' * 32}"
