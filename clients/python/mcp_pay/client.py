"""Fetching a manifest from a server.

The discovery step in `specs/mcp-pay-specification.md` section 3.1: the client
requests `{origin}/.well-known/mcp/pay.json` and parses the pricing. Standard
library only, so the package has one dependency (pydantic).
"""

from __future__ import annotations

from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen

from .errors import ManifestFetchError
from .manifest import WELL_KNOWN_PATH, McpPayManifest

DEFAULT_TIMEOUT_SECONDS = 10.0


def manifest_url(origin: str) -> str:
    """The manifest URL for `origin`, per section 1 of the specification."""
    parts = urlsplit(origin)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError(f"origin must be an http(s) URL such as https://example.com, got {origin!r}")
    path = parts.path.rstrip("/")
    if not path.endswith(WELL_KNOWN_PATH):
        path += WELL_KNOWN_PATH
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def fetch_manifest(origin: str, *, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> McpPayManifest:
    """Fetch and parse the manifest served by `origin`.

    Raises `ManifestFetchError` when the server cannot be reached, does not
    return 200, or does not send `application/json` as the specification
    requires, and `InvalidJson` or `InvalidManifest` when the body does not
    parse as a manifest.
    """
    url = manifest_url(origin)
    request = Request(url, headers={"Accept": "application/json"})
    try:
        with urlopen(request, timeout=timeout) as response:
            status = response.status
            content_type = response.headers.get("Content-Type", "")
            body = response.read()
    except HTTPError as error:
        raise ManifestFetchError(f"{url} returned HTTP {error.code}") from error
    except URLError as error:
        raise ManifestFetchError(f"could not reach {url}: {error.reason}") from error
    except OSError as error:
        # A socket that hangs or resets after the connection opens.
        raise ManifestFetchError(f"could not read {url}: {error}") from error

    if status != 200:
        raise ManifestFetchError(f"{url} returned HTTP {status}")
    if not content_type.lower().startswith("application/json"):
        raise ManifestFetchError(
            f"{url} returned Content-Type {content_type!r}, expected application/json"
        )
    return McpPayManifest.from_json(body)
