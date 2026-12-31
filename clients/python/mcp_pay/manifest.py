"""The manifest root, mirroring `crates/mcp-pay-schema/src/manifest.rs`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .errors import InvalidJson, InvalidManifest
from .pricing import Pricing, PricingRule
from .rails import PaymentRail
from .sla import PaymentSla
from .stats import PaymentStats

# `WELL_KNOWN_PATH`, `SCHEMA_VERSION` and `SCHEMA_URL` from lib.rs.
WELL_KNOWN_PATH = "/.well-known/mcp/pay.json"
SCHEMA_VERSION = "0.1"
SCHEMA_URL = "https://mcp-pay.io/schema/v0.1/pay.schema.json"


def _describe(error: ValidationError) -> tuple[str, str | None]:
    """Turn a pydantic error into one readable message and a field name."""
    problems = []
    first_field = None
    for item in error.errors():
        location = ".".join(str(part) for part in item["loc"]) or "<root>"
        if first_field is None:
            first_field = location
        problems.append(f"{location}: {item['msg']}")
    return "; ".join(problems), first_field


class McpPayManifest(BaseModel):
    """`McpPayManifest` in manifest.rs.

    Unknown fields are kept rather than rejected: the manifest has an
    `extensions` object for vendor data, and servers may add fields before this
    client learns about them.
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    schema_url: str | None = Field(default=None, alias="$schema")
    mcp_pay: str = Field(pattern=r"^\d+\.\d+$")
    server_card: str | None = None
    pricing: Pricing
    accepts: list[PaymentRail]
    payment_sla: PaymentSla | None = None
    stats: PaymentStats | None = None
    extensions: dict[str, Any] | None = None

    def price_for_tool(self, tool_name: str) -> PricingRule | None:
        """The rule that prices `tool_name`, or None when nothing prices it."""
        return self.pricing.price_for_tool(tool_name)

    def rails_by_priority(self) -> list[PaymentRail]:
        """Accepted rails, preferred first (`priority` lower is preferred)."""
        return sorted(self.accepts, key=lambda rail: rail.priority)

    @classmethod
    def from_dict(cls, document: Any) -> McpPayManifest:
        """Parse a decoded manifest, raising `InvalidManifest` with the field."""
        if not isinstance(document, dict):
            raise InvalidManifest("the manifest must be a JSON object")
        try:
            return cls.model_validate(document)
        except ValidationError as error:
            message, field = _describe(error)
            raise InvalidManifest(message, field=field) from error

    @classmethod
    def from_json(cls, document: str | bytes | bytearray) -> McpPayManifest:
        """Parse manifest JSON text, raising `InvalidJson` when it is not JSON."""
        try:
            decoded = json.loads(document)
        except json.JSONDecodeError as error:
            raise InvalidJson(f"the manifest is not valid JSON: {error}") from error
        return cls.from_dict(decoded)

    @classmethod
    def from_file(cls, path: str | Path) -> McpPayManifest:
        """Read a manifest from a local file."""
        return cls.from_json(Path(path).read_bytes())


def price_for_tool(manifest: McpPayManifest, tool_name: str) -> PricingRule | None:
    """The pricing rule for `tool_name`: the tool override, else the default.

    The same lookup as `Pricing::get_tool_pricing` in pricing.rs. None means
    the manifest does not price this tool, which is not the same as free.
    """
    return manifest.price_for_tool(tool_name)
