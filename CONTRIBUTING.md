# Contributing to `tardigrade`

Thank you for contributing to `tardigrade`!

## Workflow

1. Check [`JOIN.md`](JOIN.md), [`docs/ROADMAP.md`](docs/ROADMAP.md), and [open issues](https://github.com/tedin7/tardigrade/issues).
2. Keep each pull request focused on a single issue or small cohesive change.
3. Add or update unit tests under `src/*_tests.blood` for every behavior change (especially privacy/redaction rules, thresholds, or exporter escaping).
4. Verify before pushing:
   ```sh
   blood check --all-errors
   blood lint
   BLOOD_NO_VERDICT_CACHE=1 blood test
   ```
5. State clearly in your PR description which exact commands you ran and confirm no real hostnames, IPs, credentials, or unredacted logs were added.

## Design Guidelines

- Read-only first: remote shell scripts collected by `tardigrade` must never modify databases, configs, or files on target hosts.
- Privacy first: scrub SQL literals, Redis key suffixes, MongoDB values, tokens, and PII-bearing path segments before leaving the target host.
- Missing values stay `null` (never coerced to `0`).
- Keep XSS escaping (`html_esc`) intact in `src/export.blood`.
