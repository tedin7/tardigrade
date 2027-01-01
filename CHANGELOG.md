# Changelog

All notable changes to `tardigrade` are documented in this file.

## [Unreleased]

- Add GitHub Pages showcase (`index.html`, `.nojekyll`, `site/headline.png`, `site/share.png`, `site/demo.mp4`).
- Add contributor onboarding stack (`JOIN.md`, `CONTRIBUTING.md`, `docs/ROADMAP.md`, `llms.txt`, `AGENTS.md`, `SECURITY.md`, `skills/tardigrade/SKILL.md`, Blood `0.0.28` CI workflow).

## [0.2.2]

- Fix PostgreSQL idle-in-transaction reporting to surface the oldest idle-in-tx query text instead of `max(query)`.

## [0.2.0]

- Cross-layer HTTP (`pagine`) ↔ DB correlation (`correlazioni`) without eBPF or TSDB.
- Portable exporters: JSON (default), Markdown (`--format markdown`), Prometheus textfile (`--prom-out`), and XSS-safe HTML (`--html-out`).
- Built-in `--bench-logs` and `--bench-sql` benchmark modes (`bench/`).
