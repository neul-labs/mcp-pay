#!/usr/bin/env python3
"""Check what a tool costs before calling it, using manifest files.

Runs offline: it reads local manifests, never the network, and the tools below
are stubs, so nothing is paid for.

    python examples/budget_guard.py [path/to/manifest.json ...]

With no argument it reads both manifests in `examples/manifests/`:
`weather.json` is the example from section 6 of
`specs/mcp-pay-specification.md`, and `no-default.json` is the shape a server
serves when it prices only the tools it lists (`Pricing::default()` plus
`add_tool`, as in `crates/mcp-pay-schema/src/pricing.rs`).
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

# Run from a checkout without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp_pay import BudgetGuard, BudgetRefused, BudgetedTool, McpPayManifest  # noqa: E402

MANIFESTS = Path(__file__).resolve().parent / "manifests"
BUDGET = Decimal("0.01")
CURRENCY = "USD"
TOOLS = ("get_weather", "get_forecast", "get_historical", "get_stock_price")


class StubTool:
    """Stands in for a real tool; `invoke` is the LangChain `BaseTool` shape."""

    def __init__(self, name: str) -> None:
        self.name = name

    def invoke(self, args: dict | None = None) -> dict:
        return {"tool": self.name, "args": args or {}, "result": f"answer from {self.name}"}


def describe(decision) -> str:
    return "allowed" if decision.allowed else f"refused: {decision.reason}"


def show(path: Path) -> None:
    manifest = McpPayManifest.from_file(path)
    guard = BudgetGuard(BUDGET, CURRENCY)
    rails = ", ".join(rail.rail.value for rail in manifest.rails_by_priority()) or "none"

    print(f"manifest  {path.name}")
    print(f"version   mcp_pay {manifest.mcp_pay}, rails: {rails}")
    print(f"budget    {BUDGET} {CURRENCY} per call")
    print()
    print(f"{'tool':<17}{'model':<11}{'price':<14}decision")

    wrapped = {name: BudgetedTool(StubTool(name), manifest, guard, name=name) for name in TOOLS}
    for name, tool in wrapped.items():
        decision = tool.check()
        rule = manifest.price_for_tool(name)
        model = rule.model.value if rule is not None else "-"
        if decision.price is None:
            price = "-"
        else:
            price = f"{decision.price} {decision.currency}" if decision.currency else str(decision.price)
        print(f"{name:<17}{model:<11}{price:<14}{describe(decision)}")

    print()
    print("calls")
    for name, tool in wrapped.items():
        try:
            result = tool.invoke({"city": "Pune"})
        except BudgetRefused as refused:
            print(f"{name:<17}refused, tool not called: {refused}")
        else:
            print(f"{name:<17}called: {result['result']}")
    print()


def main(argv: list[str]) -> int:
    paths = [Path(argument) for argument in argv[1:]] or sorted(MANIFESTS.glob("*.json"))
    for path in paths:
        show(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
