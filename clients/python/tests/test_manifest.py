"""Parsing manifests: every example in the repository, plus malformed input.

The malformed cases mirror the tests in
`crates/mcp-pay-schema/src/validation.rs` so the Python and Rust clients agree
on what they reject.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mcp_pay import InvalidJson, InvalidManifest, McpPayManifest

FIXTURES = Path(__file__).parent / "fixtures"
SPEC_EXAMPLES = sorted((FIXTURES / "spec").glob("*.json"))


def test_the_repository_examples_were_found() -> None:
    assert len(SPEC_EXAMPLES) == 3, [path.name for path in SPEC_EXAMPLES]


@pytest.mark.parametrize("path", SPEC_EXAMPLES, ids=lambda path: path.name)
def test_every_manifest_example_parses(path: Path) -> None:
    manifest = McpPayManifest.from_file(path)

    assert manifest.mcp_pay == "0.1"
    assert manifest.pricing.default is not None
    assert manifest.pricing.default.model == "free"
    assert manifest.accepts
    assert manifest.accepts[0].rail == "x402"
    assert manifest.accepts[0].network == "eip155:8453"


@pytest.mark.parametrize("path", SPEC_EXAMPLES, ids=lambda path: path.name)
def test_every_manifest_example_round_trips(path: Path) -> None:
    manifest = McpPayManifest.from_file(path)
    again = McpPayManifest.from_json(manifest.model_dump_json(exclude_none=True, by_alias=True))
    assert again == manifest


def test_schema_alias_is_read() -> None:
    manifest = McpPayManifest.from_file(FIXTURES / "spec" / "specification.json")
    assert manifest.schema_url == "https://mcp-pay.io/schema/v0.1/mcp-pay.schema.json"
    assert "$schema" in manifest.model_dump(exclude_none=True, by_alias=True)


def test_unknown_fields_are_kept() -> None:
    manifest = McpPayManifest.from_dict(
        {
            "mcp_pay": "0.1",
            "pricing": {"default": {"model": "free"}},
            "accepts": [],
            "extensions": {"vendor": {"region": "eu"}},
            "x_forwarded_field": True,
        }
    )
    assert manifest.extensions == {"vendor": {"region": "eu"}}
    assert manifest.x_forwarded_field is True  # type: ignore[attr-defined]


def test_invalid_json_is_rejected() -> None:
    with pytest.raises(InvalidJson):
        McpPayManifest.from_json("{not json")


def test_root_must_be_an_object() -> None:
    with pytest.raises(InvalidManifest):
        McpPayManifest.from_json("[]")


@pytest.mark.parametrize(
    ("document", "field"),
    [
        ({"pricing": {}, "accepts": []}, "mcp_pay"),
        ({"mcp_pay": "0.1", "accepts": []}, "pricing"),
        ({"mcp_pay": "0.1", "pricing": {}}, "accepts"),
        ({"mcp_pay": "0.1", "pricing": "free", "accepts": []}, "pricing"),
        ({"mcp_pay": "0.1", "pricing": {}, "accepts": {}}, "accepts"),
        ({"mcp_pay": 1, "pricing": {}, "accepts": []}, "mcp_pay"),
        ({"mcp_pay": "1.2.3", "pricing": {}, "accepts": []}, "mcp_pay"),
        ({"mcp_pay": "v0.1", "pricing": {}, "accepts": []}, "mcp_pay"),
        (
            {"mcp_pay": "0.1", "pricing": {}, "accepts": [{"rail": "invalid_rail"}]},
            "accepts.0.rail",
        ),
        ({"mcp_pay": "0.1", "pricing": {}, "accepts": [{"network": "eip155:8453"}]}, "accepts.0.rail"),
        ({"mcp_pay": "0.1", "pricing": {}, "accepts": [{"rail": 5}]}, "accepts.0.rail"),
        (
            {"mcp_pay": "0.1", "pricing": {}, "accepts": [{"rail": "x402", "priority": 300}]},
            "accepts.0.priority",
        ),
        (
            {
                "mcp_pay": "0.1",
                "pricing": {"tools": {"get_forecast": {"model": "per_call", "amount": "$0.003"}}},
                "accepts": [],
            },
            "pricing.tools.get_forecast.amount",
        ),
        (
            {
                "mcp_pay": "0.1",
                "pricing": {"tools": {"get_forecast": {"amount": "0.003"}}},
                "accepts": [],
            },
            "pricing.tools.get_forecast.model",
        ),
        (
            {
                "mcp_pay": "0.1",
                "pricing": {"tools": {"get_historical": {"model": "tiered", "tiers": [{"up_to": 0, "amount": "0.01"}]}}},
                "accepts": [],
            },
            "pricing.tools.get_historical.tiers.0.up_to",
        ),
    ],
)
def test_malformed_manifests_name_the_field(document: dict, field: str) -> None:
    with pytest.raises(InvalidManifest) as raised:
        McpPayManifest.from_dict(document)
    assert raised.value.field == field
    assert field in str(raised.value)


def test_a_malformed_manifest_from_the_spec_is_rejected() -> None:
    """The spec's example with `pricing` removed: the required field is named."""
    document = json.loads((FIXTURES / "spec" / "specification.json").read_text())
    del document["pricing"]
    with pytest.raises(InvalidManifest) as raised:
        McpPayManifest.from_dict(document)
    assert raised.value.field == "pricing"
