"""Domain errors. The API maps each to one HTTP status, so services never import FastAPI."""

from __future__ import annotations

from brigade.rbac import Forbidden

__all__ = ["Conflict", "Forbidden", "Invalid", "NotFound"]


class NotFound(Exception):
    """The thing does not exist (404)."""


class Conflict(Exception):
    """The request is valid but the current state does not allow it (409)."""


class Invalid(Exception):
    """The request breaks a rule that input validation cannot see (422)."""
