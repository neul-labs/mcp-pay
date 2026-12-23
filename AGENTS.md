# AGENTS.md

Guidance for coding agents working on mcp-pay. Humans should read [CONTRIBUTING.md](CONTRIBUTING.md) too.

mcp-pay is a payment-awareness layer for the Model Context Protocol: a manifest format (`/.well-known/mcp/pay.json`) that lets an MCP server describe its pricing and the payment rails it accepts, plus a reference server and (planned) a CLI.

## Commands

CI (`.github/workflows/ci.yml`) runs these on every push and pull request; run them yourself before opening a PR. The workspace uses Rust edition 2024, so you need Rust 1.85 or newer.

```bash
cargo build --workspace
cargo test --workspace
cargo clippy --workspace --all-targets -- -D warnings
cargo fmt --all -- --check
```

Run the reference server locally (it listens on `127.0.0.1:3000` by default; see `crates/mcp-pay-server/src/main.rs` for the environment variables):

```bash
cargo run -p mcp-pay-server
curl -s http://127.0.0.1:3000/.well-known/mcp/pay.json
```

## Layout

```
crates/
  mcp-pay-schema/   library: manifest types (manifest, pricing, rails, sla, stats) and validation
  mcp-pay-server/   reference server: config, HTTP routes (http/), payment handling (payment/), example tool (tools/)
  mcp-pay-cli/      placeholder for the registry CLI (#5)
specs/
  mcp-pay-specification.md   the specification
  schema/pay.schema.json     JSON Schema for the manifest
documentation/      MkDocs site
```

## Conventions

- The specification (`specs/`) and the Rust types in `mcp-pay-schema` must describe the same format. If you change one, change the other in the same PR and say so in the description.
- Keep `mcp-pay-schema` small and dependency-light: it is the crate meant for other projects to depend on.
- Unit tests live next to the code in `#[cfg(test)] mod tests` blocks.
- No `unwrap()` on input that comes from the network or from a manifest.

## What not to touch

- `README.md` and claims in it.
- Payment handling in `crates/mcp-pay-server/src/payment/`: do not change or relax its checks unless an issue asks for exactly that. If you think you have found a vulnerability, do not open a public issue; follow [SECURITY.md](SECURITY.md).
- Version numbers and publishing (`version` in `Cargo.toml`); releases are cut by the maintainer.

## Picking work

Open issues labelled [`agent-ready`](https://github.com/neul-labs/mcp-pay/issues?q=is%3Aopen+label%3Aagent-ready) name the files involved and have "Done when" criteria. All work is tracked on the public roadmap board: https://github.com/orgs/neul-labs/projects/1. Comment on the issue to claim it, and link it from your PR.
