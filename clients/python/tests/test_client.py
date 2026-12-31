"""Fetching a manifest over HTTP, against a local server."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from mcp_pay import (
    InvalidJson,
    InvalidManifest,
    ManifestFetchError,
    WELL_KNOWN_PATH,
    fetch_manifest,
    manifest_url,
)

FIXTURES = Path(__file__).parent / "fixtures"
MANIFEST = (FIXTURES / "spec" / "specification.json").read_bytes()


def serve(body: bytes, status: int = 200, content_type: str = "application/json") -> tuple[HTTPServer, str]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - http.server naming
            self.server.requested_path = self.path  # type: ignore[attr-defined]
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


@pytest.mark.parametrize(
    ("origin", "expected"),
    [
        ("https://example.com", "https://example.com" + WELL_KNOWN_PATH),
        ("https://example.com/", "https://example.com" + WELL_KNOWN_PATH),
        ("https://example.com/sub/path", "https://example.com/sub/path" + WELL_KNOWN_PATH),
        ("https://example.com" + WELL_KNOWN_PATH, "https://example.com" + WELL_KNOWN_PATH),
        ("http://127.0.0.1:3000", "http://127.0.0.1:3000" + WELL_KNOWN_PATH),
    ],
)
def test_manifest_url(origin: str, expected: str) -> None:
    assert manifest_url(origin) == expected


@pytest.mark.parametrize("origin", ["example.com", "ftp://example.com", ""])
def test_manifest_url_rejects_a_non_http_origin(origin: str) -> None:
    with pytest.raises(ValueError):
        manifest_url(origin)


def test_fetch_manifest_reads_the_well_known_path() -> None:
    server, origin = serve(MANIFEST)
    try:
        manifest = fetch_manifest(origin)
    finally:
        server.shutdown()

    assert server.requested_path == WELL_KNOWN_PATH  # type: ignore[attr-defined]
    assert manifest.mcp_pay == "0.1"
    assert manifest.price_for_tool("get_forecast") is not None
    assert manifest.price_for_tool("get_forecast").amount == "0.003"  # type: ignore[union-attr]


def test_fetch_manifest_accepts_a_json_content_type_with_parameters() -> None:
    server, origin = serve(MANIFEST, content_type="application/json; charset=utf-8")
    try:
        manifest = fetch_manifest(origin)
    finally:
        server.shutdown()
    assert manifest.mcp_pay == "0.1"


def test_fetch_manifest_reports_a_non_200() -> None:
    server, origin = serve(b"not found", status=404, content_type="text/plain")
    try:
        with pytest.raises(ManifestFetchError, match="404"):
            fetch_manifest(origin)
    finally:
        server.shutdown()


def test_fetch_manifest_rejects_the_wrong_content_type() -> None:
    server, origin = serve(MANIFEST, content_type="text/html")
    try:
        with pytest.raises(ManifestFetchError, match="Content-Type"):
            fetch_manifest(origin)
    finally:
        server.shutdown()


def test_fetch_manifest_rejects_invalid_json() -> None:
    server, origin = serve(b"<html>hello</html>")
    try:
        with pytest.raises(InvalidJson):
            fetch_manifest(origin)
    finally:
        server.shutdown()


def test_fetch_manifest_rejects_a_manifest_that_is_not_one() -> None:
    server, origin = serve(json.dumps({"hello": "world"}).encode())
    try:
        with pytest.raises(InvalidManifest):
            fetch_manifest(origin)
    finally:
        server.shutdown()


def test_fetch_manifest_reports_an_unreachable_server() -> None:
    server, origin = serve(MANIFEST)
    port = server.server_port
    server.shutdown()
    server.server_close()
    with pytest.raises(ManifestFetchError):
        fetch_manifest(f"http://127.0.0.1:{port}", timeout=1.0)
