"""Pricing types.

Mirrors `crates/mcp-pay-schema/src/pricing.rs` field for field, with the
`specs/schema/pay.schema.json` constraints applied where the schema is
stricter than the Rust structs (amount patterns, tier bounds, priority range).
"""

from __future__ import annotations

from decimal import Decimal
from enum import Enum
from typing import Annotated, Literal, Union

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

# `"pattern": "^\\d+(\\.\\d+)?$"` on every decimal-string field in the schema.
AMOUNT_PATTERN = r"^\d+(\.\d+)?$"


class PricingModel(str, Enum):
    """`PricingModel` in pricing.rs."""

    FREE = "free"
    PER_CALL = "per_call"
    SUBSCRIPTION = "subscription"
    TIERED = "tiered"
    METERED = "metered"


class BillingUnit(str, Enum):
    """`BillingUnit` in pricing.rs."""

    CALL = "call"
    REQUEST = "request"
    TOKEN = "token"
    BYTE = "byte"
    SECOND = "second"
    MONTH = "month"


class QuotaPeriod(str, Enum):
    """`QuotaPeriod` in pricing.rs."""

    HOUR = "hour"
    DAY = "day"
    WEEK = "week"
    MONTH = "month"


def _tier_limit(value: object) -> object:
    """Accept what the schema allows: an integer >= 1, or "unlimited"."""
    if value is None:
        # Rust's `TierLimit::Unlimited` serializes as `null` today instead of
        # "unlimited" (#47, #79). Read it as unlimited rather than reject it.
        return "unlimited"
    if isinstance(value, bool):
        raise ValueError('tier limit must be an integer or "unlimited"')
    if isinstance(value, int):
        if value < 1:
            raise ValueError("tier limit must be at least 1")
        return value
    if value == "unlimited":
        return value
    raise ValueError('tier limit must be an integer or "unlimited"')


TierLimit = Annotated[Union[int, Literal["unlimited"]], BeforeValidator(_tier_limit)]


class PricingTier(BaseModel):
    """`PricingTier` in pricing.rs."""

    model_config = ConfigDict(extra="allow")

    up_to: TierLimit
    amount: str = Field(pattern=AMOUNT_PATTERN)


class FreeQuota(BaseModel):
    """`FreeQuota` in pricing.rs."""

    model_config = ConfigDict(extra="allow")

    amount: int = Field(ge=0)
    unit: BillingUnit | None = None
    period: QuotaPeriod | None = None


class PricingRule(BaseModel):
    """`PricingRule` in pricing.rs."""

    model_config = ConfigDict(extra="allow")

    model: PricingModel
    amount: str | None = Field(default=None, pattern=AMOUNT_PATTERN)
    currency: str | None = None
    unit: BillingUnit | None = None
    tiers: list[PricingTier] | None = None
    free_quota: FreeQuota | None = None
    subscription_id: str | None = None

    @property
    def effective_unit(self) -> BillingUnit:
        """The billing unit, with the schema's `"default": "call"` applied."""
        return self.unit or BillingUnit.CALL

    @property
    def amount_decimal(self) -> Decimal | None:
        """The amount as a `Decimal`, or None when the rule has no amount."""
        return None if self.amount is None else Decimal(self.amount)

    @property
    def is_free(self) -> bool:
        return self.model is PricingModel.FREE


class Pricing(BaseModel):
    """`Pricing` in pricing.rs."""

    model_config = ConfigDict(extra="allow")

    default: PricingRule | None = None
    tools: dict[str, PricingRule] | None = None
    resources: dict[str, PricingRule] | None = None
    prompts: dict[str, PricingRule] | None = None

    @classmethod
    def with_default(cls, rule: PricingRule) -> Pricing:
        """`Pricing::with_default`."""
        return cls(default=rule)

    def add_tool(self, name: str, rule: PricingRule) -> None:
        """`Pricing::add_tool`."""
        if self.tools is None:
            self.tools = {}
        self.tools[name] = rule

    def price_for_tool(self, tool_name: str) -> PricingRule | None:
        """The tool override, else the default rule, else None.

        Mirrors `Pricing::get_tool_pricing`: an exact tool-name match wins, and
        a manifest with neither an entry for `tool_name` nor a `default` prices
        nothing, so the answer is None rather than a guess.
        """
        if self.tools is not None and tool_name in self.tools:
            return self.tools[tool_name]
        return self.default
