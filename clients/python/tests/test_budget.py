"""The budget check and the tool wrapper."""

from __future__ import annotations

from decimal import Decimal

import pytest

from mcp_pay import (
    BudgetGuard,
    BudgetRefused,
    BudgetedTool,
    McpPayManifest,
    Pricing,
    PricingRule,
)


def manifest() -> McpPayManifest:
    pricing = Pricing.with_default(PricingRule(model="free"))
    pricing.add_tool("get_weather", PricingRule(model="free"))
    pricing.add_tool("get_forecast", PricingRule(model="per_call", amount="0.003", currency="USD"))
    pricing.add_tool("get_expensive", PricingRule(model="per_call", amount="0.25", currency="USD"))
    pricing.add_tool("get_euro", PricingRule(model="per_call", amount="0.001", currency="EUR"))
    pricing.add_tool("get_historical", PricingRule(model="tiered", currency="USD", tiers=[{"up_to": 1000, "amount": "0.01"}]))
    pricing.add_tool("get_metered", PricingRule(model="metered", currency="USD"))
    return McpPayManifest(mcp_pay="0.1", pricing=pricing, accepts=[])


def test_free_tool_is_allowed() -> None:
    decision = BudgetGuard("0.01").check(manifest(), "get_weather")
    assert decision.allowed
    assert decision.price == Decimal("0")


def test_a_tool_under_budget_is_allowed() -> None:
    decision = BudgetGuard("0.01").check(manifest(), "get_forecast")
    assert decision.allowed
    assert decision.price == Decimal("0.003")
    assert decision.currency == "USD"


def test_a_tool_over_budget_is_refused() -> None:
    decision = BudgetGuard("0.01").check(manifest(), "get_expensive")
    assert not decision.allowed
    assert "over the 0.01 USD budget" in decision.reason


def test_a_tool_with_no_price_is_refused() -> None:
    pricing = Pricing(tools={"get_forecast": PricingRule(model="per_call", amount="0.003", currency="USD")})
    manifest_ = McpPayManifest(mcp_pay="0.1", pricing=pricing, accepts=[])
    decision = BudgetGuard("1.00").check(manifest_, "get_stock_price")
    assert not decision.allowed
    assert "does not price" in decision.reason


def test_a_price_in_another_currency_is_refused() -> None:
    decision = BudgetGuard("1.00", currency="USD").check(manifest(), "get_euro")
    assert not decision.allowed
    assert "EUR" in decision.reason


def test_non_per_call_pricing_is_refused() -> None:
    for tool in ("get_historical", "get_metered"):
        decision = BudgetGuard("100.00").check(manifest(), tool)
        assert not decision.allowed, tool
        assert "no fixed per-call amount" in decision.reason


def test_budget_accepts_a_decimal_a_string_or_a_float() -> None:
    for budget in (Decimal("0.003"), "0.003", 0.003):
        assert BudgetGuard(budget).check(manifest(), "get_forecast").allowed


def test_wrapper_calls_the_tool_when_allowed() -> None:
    calls: list[dict] = []

    class Tool:
        name = "get_forecast"

        def invoke(self, args: dict) -> dict:
            calls.append(args)
            return {"forecast": "sunny"}

    wrapped = BudgetedTool(Tool(), manifest(), BudgetGuard("0.01"))
    assert wrapped.invoke({"city": "Pune"}) == {"forecast": "sunny"}
    assert calls == [{"city": "Pune"}]


def test_wrapper_refuses_and_does_not_call_the_tool() -> None:
    calls: list[dict] = []

    class Tool:
        name = "get_expensive"

        def invoke(self, args: dict) -> dict:
            calls.append(args)
            return {}

    wrapped = BudgetedTool(Tool(), manifest(), BudgetGuard("0.01"))
    with pytest.raises(BudgetRefused, match="over the 0.01 USD budget"):
        wrapped.invoke({})
    assert calls == []


def test_wrapper_takes_an_explicit_name() -> None:
    class Tool:
        name = "get_forecast"

        def invoke(self, args: dict) -> dict:
            return {}

    wrapped = BudgetedTool(Tool(), manifest(), BudgetGuard("0.01"), name="get_expensive")
    with pytest.raises(BudgetRefused):
        wrapped.invoke({})
