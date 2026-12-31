# Test fixtures

Manifests copied verbatim from the repository, so the tests parse the same
documents a reader of the spec or docs would copy:

- `specification.json` from `specs/mcp-pay-specification.md`
- `docs-payment-manifest.json` from `documentation/docs/payment-manifest.md`
- `readme.json` from `README.md`

`reference-server.json` was captured from the reference server
(`cargo run -p mcp-pay-server`, then `GET /.well-known/mcp/pay.json`); the
command that produced it is in `clients/python/README.md`.
