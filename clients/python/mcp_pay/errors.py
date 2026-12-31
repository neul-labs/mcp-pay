"""Errors raised by this package.

`crates/mcp-pay-schema/src/validation.rs` defines `ValidationError` with the
variants `InvalidJson`, `SchemaValidation`, `MissingField` and `InvalidValue`.
`InvalidJson` and `InvalidManifest` here cover those four: a manifest that
fails a required field or a value check is reported as `InvalidManifest` with
the offending field named.
"""

from __future__ import annotations


class ManifestError(ValueError):
    """Base class for every error this package raises."""


class InvalidJson(ManifestError):
    """The document is not JSON."""


class InvalidManifest(ManifestError):
    """The document is JSON but not a valid mcp-pay manifest."""

    def __init__(self, message: str, *, field: str | None = None) -> None:
        if field and not message.startswith(f"{field}:"):
            message = f"{field}: {message}"
        super().__init__(message)
        self.field = field


class ManifestFetchError(ManifestError):
    """The manifest could not be fetched from the server."""


class BudgetRefused(ManifestError):
    """A tool call was refused because its price is over budget or unknown."""
