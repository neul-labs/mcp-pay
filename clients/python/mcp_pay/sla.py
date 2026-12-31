"""Payment SLA types, mirroring `crates/mcp-pay-schema/src/sla.rs`."""

from __future__ import annotations

from enum import Enum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from .pricing import AMOUNT_PATTERN


class RefundPolicy(str, Enum):
    """`RefundPolicy` in sla.rs."""

    NO_REFUNDS = "no_refunds"
    FULL_REFUND_ON_FAILURE = "full_refund_on_failure"
    PRO_RATED = "pro_rated"
    TIME_LIMITED = "time_limited"
    CUSTOM = "custom"


class PaymentSla(BaseModel):
    """`PaymentSla` in sla.rs."""

    model_config = ConfigDict(extra="allow")

    settlement_time_seconds: dict[str, Annotated[int, Field(ge=0)]] | None = None
    refund_policy: RefundPolicy | None = None
    escrow_available: bool | None = None
    dispute_contact: str | None = None
    max_payment_usd: str | None = Field(default=None, pattern=AMOUNT_PATTERN)
    min_payment_usd: str | None = Field(default=None, pattern=AMOUNT_PATTERN)
