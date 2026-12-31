"""Refuse a tool call when the manifest's price is over budget.

No payments happen here. This reads the manifest and decides whether a call is
allowed, which is the check an agent needs before it calls a paid tool.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from .errors import BudgetRefused
from .manifest import McpPayManifest
from .pricing import PricingModel, PricingRule


@dataclass(frozen=True)
class Decision:
    """The outcome of a budget check."""

    allowed: bool
    reason: str
    price: Decimal | None = None
    currency: str | None = None
    rule: PricingRule | None = None


class Guard:
    """A check that a tool's price is acceptable."""

    def check(self, manifest: McpPayManifest, tool_name: str) -> Decision:  # pragma: no cover
        raise NotImplementedError


class BudgetGuard(Guard):
    """Allow a call when the manifest's per-call price is within `budget`.

    A tool the manifest does not price is refused rather than treated as free:
    the whole point of reading the manifest is to know the cost first.
    """

    def __init__(self, budget: Decimal | str | float, currency: str = "USD") -> None:
        self.budget = Decimal(str(budget))
        self.currency = currency

    def check(self, manifest: McpPayManifest, tool_name: str) -> Decision:
        rule = manifest.price_for_tool(tool_name)
        if rule is None:
            return Decision(
                False,
                f"the manifest does not price {tool_name!r} and has no default",
            )
        if rule.is_free:
            return Decision(True, "free", Decimal("0"), rule.currency, rule)
        if rule.model is not PricingModel.PER_CALL:
            return Decision(
                False,
                f"{rule.model.value} pricing has no fixed per-call amount to compare",
                None,
                rule.currency,
                rule,
            )
        price = rule.amount_decimal
        if price is None:
            return Decision(False, "per_call pricing has no amount", None, rule.currency, rule)
        if rule.currency is not None and rule.currency.upper() != self.currency.upper():
            return Decision(
                False,
                f"the price is in {rule.currency} and the budget is in {self.currency}",
                price,
                rule.currency,
                rule,
            )
        currency = rule.currency or self.currency
        if price > self.budget:
            return Decision(
                False,
                f"{price} {currency} per call is over the {self.budget} {self.currency} budget",
                price,
                currency,
                rule,
            )
        return Decision(True, f"{price} {currency} per call is within budget", price, currency, rule)


class InvokableTool(Protocol):
    """The part of the LangChain `BaseTool` interface this wrapper needs."""

    name: str

    def invoke(self, args: dict[str, Any] | None = None) -> Any: ...


class BudgetedTool:
    """Wrap a tool so a call over budget raises instead of spending.

    `tool` is any object with `invoke(args: dict)`, which is what a LangChain
    `BaseTool` (and a `@tool`-decorated function) provides, so the wrapper
    drops into a LangGraph node without a LangChain dependency here.
    """

    def __init__(
        self,
        tool: InvokableTool,
        manifest: McpPayManifest,
        guard: Guard,
        *,
        name: str | None = None,
    ) -> None:
        self.tool = tool
        self.manifest = manifest
        self.guard = guard
        self.name = name or getattr(tool, "name", None) or getattr(tool, "__name__", "tool")

    def check(self) -> Decision:
        """The decision this wrapper would act on, without calling the tool."""
        return self.guard.check(self.manifest, self.name)

    def invoke(self, args: dict[str, Any] | None = None) -> Any:
        decision = self.check()
        if not decision.allowed:
            raise BudgetRefused(f"{self.name}: {decision.reason}")
        return self.tool.invoke(args or {})

    def __call__(self, args: dict[str, Any] | None = None) -> Any:
        return self.invoke(args)
