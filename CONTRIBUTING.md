# Contributing

Thanks for your interest in contributing. This project is part of an active development portfolio; APIs and behavior may change between releases. Issues and PRs are welcome.

## Reporting issues

When opening an issue, please include:

- The version (or commit) you're on
- Your platform / language runtime version
- A minimal reproduction
- What you expected vs. what happened

If you have a fix or workaround, mention it — even partial information helps.

## Pull requests

1. **Fork** the repository and create a feature branch from `main`.
2. **Make focused changes**: keep each PR scoped to one logical change.
3. **Add tests** for new behavior or bug fixes when there's a reasonable place to put them.
4. **Run existing tests** locally and ensure they pass.
5. **Write a clear commit message** that explains *why* the change is needed, not just *what* changed.
6. **Open a PR** with a description that covers motivation, approach, and any tradeoffs.

Smaller, well-described PRs are merged faster than large multi-purpose ones.

## Code style

- Match the existing style in the file you're editing.
- If the repo has a formatter or linter configured (`rustfmt`, `black`, `prettier`, etc.), run it before pushing.
- Add type annotations where the language supports them.
- Avoid drive-by reformatting unrelated code in the same PR.

## Tests

- Add tests for new behavior when there's a reasonable place to put them.
- Update tests that the change breaks rather than deleting them; if behavior is genuinely deprecated, document why in the PR.

## Documentation

- Update the README or docs site (`documentation/`) when public behavior changes.
- New features that are reachable from the public API need at least a one-paragraph note.

## Areas that need help

- Documentation polish and missing examples
- Test coverage on edge cases
- Platform-specific bug reports
- Real-world usage notes

## Finding something to work on

- [Good first issues](https://github.com/neul-labs/mcp-pay/issues?q=is%3Aopen+is%3Aissue+label%3A%22good+first+issue%22): small and self-contained, each with file pointers and "Done when" criteria.
- [Help wanted](https://github.com/neul-labs/mcp-pay/issues?q=is%3Aopen+is%3Aissue+label%3A%22help+wanted%22): larger pieces the maintainers would welcome.
- `agent-ready`: the issue alone is enough for a coding agent (or a person who likes a precise brief).
- `track: agent-infra`: mcp-pay belongs to this track, with ormai, memorg, stratafs and fastworker. If you like this area, try one of those next.

All open work is also on the public roadmap board: https://github.com/orgs/neul-labs/projects/1 (filter by the `mcp-pay` repository).

### Claiming an issue

1. Comment "I'd like to take this" on the issue. If nobody else has claimed it, it is yours.
2. If there is no pull request or update from you within 7 days, the issue is released and someone else may take it. Comment again if you need more time.
3. One issue per pull request. Link it with `Fixes #N`.

### Pull request expectations

- CI runs `cargo fmt --all -- --check`, `cargo clippy --workspace --all-targets -- -D warnings` and `cargo test --workspace`; run them before you push.
- Bug fixes come with a test that failed before the fix. New behaviour comes with a test.
- Changes to the manifest format update the specification, the JSON Schema and the Rust types in the same pull request.
- Small, focused pull requests are reviewed first, usually within a few days.

Ask questions in this repository's [Q&A discussions](https://github.com/neul-labs/mcp-pay/discussions/categories/q-a). Merged pull requests count toward your contributor profile on [neul-labs/talent](https://github.com/neul-labs/talent).

If you'd like ongoing guidance while you contribute, see the [Open Source Mentorship Programme](https://github.com/orgs/neul-labs/discussions/1). The organization-wide [contributing guide](https://github.com/neul-labs/.github/blob/main/CONTRIBUTING.md) and [code of conduct](CODE_OF_CONDUCT.md) also apply.

## Releasing

Maintainers only. Move the `[Unreleased]` entries in `CHANGELOG.md` under a new `## [X.Y.Z] - YYYY-MM-DD` heading, bump the workspace version in `Cargo.toml`, and merge that to `main`.
Then tag the merge commit `vX.Y.Z` and push the tag (`git tag vX.Y.Z && git push origin vX.Y.Z`).
The release workflow creates the GitHub Release with that `CHANGELOG.md` section as its notes, and fails if the section is missing. The workflow does not publish to crates.io.

## Code of conduct

- Be respectful and constructive.
- Focus on technical merit.
- Help others learn and improve.
- Don't tolerate harassment.

## Questions

Open an issue tagged `question` if you're unsure about:

- Whether a contribution is in scope
- How to set up the development environment
- Architecture or design decisions
- Whether a feature is planned

For security matters, report privately through [Report a vulnerability](https://github.com/neul-labs/mcp-pay/security/advisories/new). For everything else, open an issue or start a discussion.
