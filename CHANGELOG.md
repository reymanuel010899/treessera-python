# Changelog

All notable changes to the Tessera SDK are documented here. This project
follows [Semantic Versioning](https://semver.org/) and
[Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
- Multi-capability handler routing with per-skill JSON schemas.
- Typed pause/resume collaboration envelopes with idempotent continuations.
- Required client-side schema validation before negotiation.
- Side-effect-free preview renderers and typed action proposals.

## [0.1.1] - 2026-07-24

### Fixed
- Project URLs (Homepage/Repository/Changelog/Issues) now point at the real
  repository, `github.com/reymanuel010899/treessera-python`, so the links on
  the PyPI page resolve. No code changes.

## [0.1.0] - 2026-07-24

Initial release.

### Added
- `Agent` — the provider facade: persistent ed25519 identity, published A2A
  card declaring the trust extension, full negotiation
  (`task.request → offer → counter → accept → result`) with a private reserve,
  the signature challenge (`trust.challenge → trust.proof`), evidence on
  results, self-registration, and a stdlib HTTP server. `@agent.task` +
  `agent.run(port)`.
- `Client` — the requester facade: registry discovery, direct card fetch,
  cryptographic `verify()` (nonce challenge with binding + signature checks),
  single-round negotiation, and `delegate()` that refuses unverified agents by
  default.
- Building blocks exported for advanced/clean-room use: `Identity`, `Pricing`,
  `Evidence`, `build_card`, `AgentServer`, and the `protocol` envelope helpers
  and message-type constants.
- Configurable trust-extension URI via `treessera/config.py` or the
  `TREESSERA_URI` environment variable.
- Runnable examples (`examples/terraform_agent.py`, `examples/requester.py`)
  and a full test suite (40 tests, incl. an end-to-end run over real HTTP).

[Unreleased]: https://github.com/reymanuel010899/treessera-python/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/reymanuel010899/treessera-python/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/reymanuel010899/treessera-python/releases/tag/v0.1.0
