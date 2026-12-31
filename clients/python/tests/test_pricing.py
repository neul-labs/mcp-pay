"""Price lookup rules, mirroring `Pricing::get_tool_pricing`.

The cases match `test_pricing_get_tool` in
`crates/mcp-pay-schema/src/pricing.rs`.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from mcp_pay import (
    BillingUnit,
    McpPayManifest,
    Pricing,
    PricingModel,
    PricingRule,
    PricingTier,
    price_for_tool,
)


def manifest_with(pricing: Pricing) -> McpPayManifest:
    return McpPayManifest(mcp_pay="0.1", pricing=pricing, accepts=[])


def test_tool_override_wins_over_the_default() -> None:
    pricing = Pricing.with_default(PricingRule(model=PricingModel.FREE))
    pricing.add_tool("get_forecast", PricingRule(model=PricingModel.PER_CALL, amount="0.003", currency="USD"))
    manifest = manifest_with(pricing)

    rule = price_for_tool(manifest, "get_forecast")
    assert rule is not None
    assert rule.model is PricingModel.PER_CALL
    assert rule.amount_decimal == Decimal("0.003")
    assert rule.currency == "USD"


def test_an_unlisted_tool_falls_back_to_the_default() -> None:
    pricing = Pricing.with_default(PricingRule(model=PricingModel.PER_CALL, amount="0.01", currency="USD"))
    manifest = manifest_with(pricing)

    rule = price_for_tool(manifest, "some_tool")
    assert rule is not None
    assert rule.amount == "0.01"


def test_an_unlisted_tool_with_no_default_has_no_price() -> None:
    manifest = manifest_with(Pricing(tools={"get_forecast": PricingRule(model=PricingModel.PER_CALL, amount="0.003")}))

    assert price_for_tool(manifest, "get_forecast") is not None
    assert price_for_tool(manifest, "unknown_tool") is None
    assert price_for_tool(manifest, "get_forecast_extra") is None


def test_empty_pricing_prices_nothing() -> None:
    manifest = manifest_with(Pricing())
    assert price_for_tool(manifest, "anything") is None


def test_lookup_is_exact_case_sensitive() -> None:
    manifest = manifest_with(Pricing(tools={"get_forecast": PricingRule(model=PricingModel.FREE)}))
    assert price_for_tool(manifest, "Get_Forecast") is None


def test_effective_unit_defaults_to_call() -> None:
    assert PricingRule(model=PricingModel.PER_CALL, amount="0.003").effective_unit is BillingUnit.CALL
    assert PricingRule(model=PricingModel.PER_CALL, amount="0.003", unit=BillingUnit.TOKEN).effective_unit is BillingUnit.TOKEN


def test_free_rule_has_no_amount() -> None:
    rule = PricingRule(model=PricingModel.FREE)
    assert rule.is_free
    assert rule.amount_decimal is None


@pytest.mark.parametrize("up_to", [1000, "unlimited", None])
def test_tier_limits(up_to: object) -> None:
    rule = PricingRule(model=PricingModel.TIERED, tiers=[{"up_to": up_to, "amount": "0.01"}])
    assert rule.tiers is not None
    assert rule.tiers[0].up_to == ("unlimited" if up_to is None else up_to)


def test_tiered_rule_from_the_reference_shape() -> None:
    rule = PricingRule(
        model=PricingModel.TIERED,
        currency="USD",
        unit="call",
        tiers=[
            PricingTier(up_to=1000, amount="0.01"),
            PricingTier(up_to=10000, amount="0.008"),
            PricingTier(up_to="unlimited", amount="0.005"),
        ],
    )
    assert [tier.up_to for tier in rule.tiers or []] == [1000, 10000, "unlimited"]
    assert rule.amount_decimal is None


def test_pricing_construction_matches_the_rust_helpers() -> None:
    pricing = Pricing.with_default(PricingRule(model=PricingModel.FREE))
    pricing.add_tool("get_weather", PricingRule(model=PricingModel.FREE))
    pricing.add_tool("get_forecast", PricingRule(model=PricingModel.PER_CALL, amount="0.003", currency="USD"))
    assert set(pricing.tools or {}) == {"get_weather", "get_forecast"}
    assert pricing.price_for_tool("get_weather") is not None
