from __future__ import annotations


class RepositoryError(Exception):
    """Base exception raised when a repository operation fails."""

    pass


class EntityNotFoundError(RepositoryError):
    """Raised when an entity with a specific identifier is not found."""

    pass
