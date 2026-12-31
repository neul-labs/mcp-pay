"""Payment rail types, mirroring `crates/mcp-pay-schema/src/rails.rs`."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class RailType(str, Enum):
    """`RailType` in rails.rs."""

    X402 = "x402"
    MPP = "mpp"
    LIGHTNING = "lightning"
    CARD = "card"
    ACH = "ach"
    CUSTOM = "custom"


class PaymentRail(BaseModel):
    """`PaymentRail` in rails.rs."""

    model_config = ConfigDict(extra="allow")

    rail: RailType
    network: str | None = None
    asset: str | None = None
    contract: str | None = None
    pay_to: str | None = None
    facilitator: str | None = None
    provider: str | None = None
    lnurl: str | None = None
    checkout_url: str | None = None
    # u8 in Rust; the schema has a minimum of 0 but no maximum (#69).
    priority: int = Field(default=0, ge=0, le=255)
