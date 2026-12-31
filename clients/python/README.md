# mcp-pay (Python)

A small client that reads an [mcp-pay manifest](../../specs/mcp-pay-specification.md)
and answers one question before an agent calls a tool: what does this call cost,
and is it within budget?

It mirrors `crates/mcp-pay-schema` type for type, so a manifest parses the same
way here as it does in the Rust crate. Nothing here makes a payment; it reads
pricing and refuses calls it cannot afford.

## Install

```sh
cd clients/python
pip install -e ".[test]"
```

The only runtime dependency is `pydantic>=2.6`. Fetching uses the standard
library.

## Use

```python
from decimal import Decimal

from mcp_pay import BudgetGuard, BudgetRefused, BudgetedTool, fetch_manifest, price_for_tool

manifest = fetch_manifest("https://weather.example.com")   # GET /.well-known/mcp/pay.json

rule = price_for_tool(manifest, "get_forecast")
print(rule.model, rule.amount, rule.currency)              # per_call 0.003 USD

guard = BudgetGuard(Decimal("0.01"), "USD")
tool = BudgetedTool(langchain_tool, manifest, guard)       # any object with .invoke(args)

tool.invoke({"city": "Pune"})                              # runs
# BudgetRefused: get_historical: tiered pricing has no fixed per-call amount to compare
```

`BudgetedTool` needs only `name` and `invoke(args)`, which is the
`langchain_core.tools.BaseTool` interface, so a LangChain tool, a
`@tool`-decorated function or an MCP tool adapter all fit without LangChain
being installed here.

### Price lookup

`price_for_tool(manifest, name)` and `manifest.price_for_tool(name)` return the
tool's own rule, else the manifest's `default` rule, else `None`. That is
`Pricing::get_tool_pricing` in `crates/mcp-pay-schema/src/pricing.rs`, and `None`
means "the manifest does not price this tool", which is not the same as free.

### What the budget check decides

| Manifest says | Decision |
| --- | --- |
| `model: free` | allowed, price 0 |
| `model: per_call` with an amount, within budget and in the budget's currency | allowed |
| `model: per_call` over budget, or in another currency | refused, with the price |
| `model: tiered`, `metered` or `subscription` | refused: no fixed per-call amount to compare |
| no rule for the tool and no `default` | refused: unknown cost |

## Errors

`ManifestFetchError` for a server that cannot be reached, is not 200, or does
not send `application/json`; `InvalidJson` for a body that is not JSON;
`InvalidManifest` for a body that is JSON but not a manifest, with `.field`
naming the offending field; `BudgetRefused` when a wrapped tool refuses a call.
All of them subclass `ManifestError`.

## Differences from the Rust types

The JSON Schema is the source of truth, so this package is stricter than the
Rust structs where the schema is stricter, and lenient where the Rust types
currently emit something the schema does not allow:

- `amount` strings must match `^\d+(\.\d+)?$`, `priority` is 0-255 (Rust `u8`)
  and `mcp_pay` must match `^\d+\.\d+$`, all as in the schema. The Rust
  `PricingRule` stores `amount` as an unvalidated `String`.
- A tier limit of `null` is read as `"unlimited"`. `TierLimit::Unlimited`
  serializes as `null` today (#47, #79); the schema asks for the string.
- `PaymentStats.trust_score()` gives a zero transaction count no weight
  instead of the negative infinity Rust returns (#49).

## Tests

```sh
cd clients/python
pytest
```

The tests parse every manifest example in the repository (`specs/`,
`documentation/`, `README.md`), cover the lookup rules, fetch from a local HTTP
server, and run the example offline. Fixtures are copied verbatim from those
files; see `tests/fixtures/README.md`.

`examples/budget_guard.py` is the runnable version of the snippet above:

```sh
python examples/budget_guard.py
```
