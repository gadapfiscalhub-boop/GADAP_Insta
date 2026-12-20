"""Server-side Fernet vault for Meta / Google Drive / OneDrive OAuth tokens."""

from __future__ import annotations

from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken


class TokenVault:
    """Encrypts sensitive integration tokens at rest and returns opaque vault:// refs."""

    def __init__(self, encryption_key: str = "") -> None:
        key_bytes = (
            encryption_key.strip().encode("utf-8")
            if encryption_key.strip()
            else Fernet.generate_key()
        )
        self._fernet = Fernet(key_bytes)
        self._store: dict[str, bytes] = {}

    def store_secret(self, namespace: str, plaintext: str) -> str:
        clean_ns = namespace.strip().lower().replace("/", "_")
        vault_ref = f"vault://{clean_ns}/{uuid4()}"
        self._store[vault_ref] = self._fernet.encrypt(plaintext.encode("utf-8"))
        return vault_ref

    def retrieve_secret(self, vault_ref: str) -> str | None:
        token = self._store.get(vault_ref)
        if token is None:
            return None
        try:
            return self._fernet.decrypt(token).decode("utf-8")
        except InvalidToken:
            return None

    def revoke_secret(self, vault_ref: str) -> bool:
        return self._store.pop(vault_ref, None) is not None

    def has_secret(self, vault_ref: str | None) -> bool:
        return bool(vault_ref and vault_ref in self._store)
