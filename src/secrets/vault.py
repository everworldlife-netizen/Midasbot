"""ChaCha20-Poly1305 encrypted secrets vault.

Provides encrypted storage for sensitive values (API keys, private keys)
using the ChaCha20-Poly1305 AEAD cipher — the same approach used by
ZeroClaw and BearClaw, closing a key competitive gap.

Usage:
    vault = SecretsVault.from_passphrase("my-strong-passphrase", vault_path)
    vault.set("kalshi_api_key", "abc123")
    key = vault.get("kalshi_api_key")

The vault file is a JSON document where each value is independently
encrypted. The encryption key is derived from the passphrase using
PBKDF2-HMAC-SHA256 with a per-vault salt.

Environment variable: VAULT_PASSPHRASE overrides the passphrase argument.
"""

import base64
import json
import logging
import os
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_PBKDF2_ITERATIONS = 600_000
_KEY_LEN = 32   # ChaCha20 uses 256-bit keys


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    """Derive a 256-bit key from passphrase + salt using PBKDF2-HMAC-SHA256."""
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives import hashes

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=_KEY_LEN,
        salt=salt,
        iterations=_PBKDF2_ITERATIONS,
    )
    return kdf.derive(passphrase.encode("utf-8"))


def _encrypt(key: bytes, plaintext: str) -> str:
    """Encrypt plaintext with ChaCha20-Poly1305. Returns base64-encoded ciphertext."""
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

    nonce = os.urandom(12)   # 96-bit nonce
    ct = ChaCha20Poly1305(key).encrypt(nonce, plaintext.encode("utf-8"), None)
    # Prepend nonce so we can decrypt later
    return base64.b64encode(nonce + ct).decode("utf-8")


def _decrypt(key: bytes, ciphertext_b64: str) -> str:
    """Decrypt a ChaCha20-Poly1305 ciphertext."""
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

    raw = base64.b64decode(ciphertext_b64)
    nonce, ct = raw[:12], raw[12:]
    plaintext = ChaCha20Poly1305(key).decrypt(nonce, ct, None)
    return plaintext.decode("utf-8")


class SecretsVault:
    """Encrypted key-value store backed by a JSON file.

    All values are encrypted at rest using ChaCha20-Poly1305.
    The vault file contains:
      {
        "_salt": "<base64>",
        "<key>": "<encrypted base64>",
        ...
      }
    """

    def __init__(self, key: bytes, vault_path: Path):
        self._key = key
        self._path = vault_path
        self._data: dict[str, str] = {}
        self._load()

    # ------------------------------------------------------------------
    # Factory methods
    # ------------------------------------------------------------------

    @classmethod
    def from_passphrase(
        cls,
        passphrase: str,
        vault_path: str | Path,
    ) -> "SecretsVault":
        """Open or create a vault, deriving the key from a passphrase.

        If the vault file does not exist, a new salt is generated and saved.
        """
        try:
            from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305  # noqa
        except ImportError:
            raise RuntimeError(
                "SecretsVault requires the 'cryptography' package. "
                "Install it with: pip install cryptography"
            )

        vault_path = Path(vault_path)
        vault_path.parent.mkdir(parents=True, exist_ok=True)

        if vault_path.exists():
            raw = json.loads(vault_path.read_text())
            salt = base64.b64decode(raw["_salt"])
        else:
            salt = os.urandom(32)
            vault_path.write_text(
                json.dumps({"_salt": base64.b64encode(salt).decode()}, indent=2)
            )

        key = _derive_key(passphrase, salt)
        return cls(key, vault_path)

    @classmethod
    def from_env(cls, vault_path: str | Path) -> Optional["SecretsVault"]:
        """Create a vault using VAULT_PASSPHRASE environment variable.

        Returns None if VAULT_PASSPHRASE is not set.
        """
        passphrase = os.environ.get("VAULT_PASSPHRASE")
        if not passphrase:
            return None
        return cls.from_passphrase(passphrase, vault_path)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set(self, name: str, value: str) -> None:
        """Encrypt and store a secret."""
        if name.startswith("_"):
            raise ValueError("Secret names must not start with '_'")
        self._data[name] = _encrypt(self._key, value)
        self._save()
        logger.debug("Vault: stored secret '%s'", name)

    def get(self, name: str, default: str = "") -> str:
        """Retrieve and decrypt a secret. Returns default if not found."""
        enc = self._data.get(name)
        if enc is None:
            return default
        try:
            return _decrypt(self._key, enc)
        except Exception as e:
            logger.error("Vault: failed to decrypt '%s': %s", name, e)
            return default

    def delete(self, name: str) -> bool:
        """Remove a secret from the vault. Returns True if it existed."""
        if name not in self._data:
            return False
        del self._data[name]
        self._save()
        return True

    def list_keys(self) -> list[str]:
        """Return all stored secret names (not their values)."""
        return list(self._data.keys())

    def has(self, name: str) -> bool:
        return name in self._data

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self):
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text())
            self._data = {k: v for k, v in raw.items() if not k.startswith("_")}
        except Exception as e:
            logger.error("Vault: failed to load %s: %s", self._path, e)

    def _save(self):
        try:
            raw = json.loads(self._path.read_text()) if self._path.exists() else {}
            # Preserve _salt and other metadata
            meta = {k: v for k, v in raw.items() if k.startswith("_")}
            meta.update(self._data)
            self._path.write_text(json.dumps(meta, indent=2))
        except Exception as e:
            logger.error("Vault: failed to save %s: %s", self._path, e)
