from __future__ import annotations

import os
import re
from typing import Mapping, Protocol, runtime_checkable

# Pattern to detect common authorization/secret header values or tokens
_SECRET_PATTERN = re.compile(
    r"(?i)(bearer\s+[a-z0-9_\-\.]{8,}|token\s+[a-z0-9_\-\.]{8,}|(?:key|secret|password|api[_\-]?key)\s*[:=]\s*[^\s,;]+)",
)


def sanitize_sensitive_data(text: str) -> str:
    """
    Scrub credentials, tokens, or secret values from logs and error messages.
    """
    if not text:
        return ""
    return _SECRET_PATTERN.sub("[REDACTED]", text)


@runtime_checkable
class CredentialProviderProtocol(Protocol):
    """
    Infrastructure protocol for securely resolving credentials and tokens at runtime.
    Credentials are NEVER stored in domain models or database metadata.
    """

    def resolve_secret(self, secret_name: str) -> str | None:
        """
        Resolve a secret by name. Returns None if secret is unavailable.
        """
        ...


class EnvironmentCredentialProvider:
    """
    Resolves secrets from environment variables.
    """

    def __init__(self, prefix: str = "") -> None:
        self._prefix = prefix

    def resolve_secret(self, secret_name: str) -> str | None:
        key = f"{self._prefix}{secret_name}".upper()
        return os.environ.get(key)


class InMemoryCredentialProvider:
    """
    In-memory credential provider for testing and deterministic dependency injection.
    """

    def __init__(self, secrets: Mapping[str, str] | None = None) -> None:
        self._secrets: dict[str, str] = dict(secrets) if secrets is not None else {}

    def set_secret(self, secret_name: str, value: str) -> None:
        self._secrets[secret_name] = value

    def resolve_secret(self, secret_name: str) -> str | None:
        return self._secrets.get(secret_name)
