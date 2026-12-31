# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `mcp-pay-schema`: the `mcp-pay.json` manifest for declaring tool pricing and payment rails (x402, MPP, Lightning, card), served at `/.well-known/mcp/pay.json`.
- `mcp-pay-server`: a reference Rust server with free and payment-gated endpoints using the HTTP 402 flow.
- `clients/python`: a Python client (`mcp_pay`) that reads a manifest, returns a
  tool's price with the same lookup as `Pricing::get_tool_pricing`, and wraps a
  tool so a call over budget is refused instead of made (#76).

### Changed

- `mcp-pay-server`: the x402 payment requirements in the 402 response body,
  the `X-PAYMENT-REQUIRED` header and the `paymentRequirements` sent to the
  facilitator now use the x402 wire names (`x402Version`,
  `maxAmountRequired`, `payTo`, `maxTimeoutSeconds`) instead of snake_case.
  The old snake_case names are still accepted when reading.
- `mcp-pay-server`: x402 payments are now validated against the payment
  requirement the server issued (scheme, network, amount, recipient, asset,
  resource and validity window), sent to the facilitator together with those
  requirements, settled through the facilitator's `/settle` endpoint before
  the paid response is returned, and accepted at most once per nonce.
  Payment payloads must now include an amount, a recipient (`pay_to`), a
  nonce and an expiry, and the expiry may be at most `max_timeout_seconds`
  (60 s) plus 60 s of clock skew in the future. See
  `documentation/docs/payment-flow.md` for the payload shape.
- The facilitator request body is now
  `{ x402Version, paymentPayload, paymentRequirements }` instead of the bare
  payment payload.

[Unreleased]: https://github.com/neul-labs/mcp-pay/commits/main
