# Roadmap

Planned improvements for `tardigrade` based on current limits and contributor feedback.

## Near Term (Good First Issues)

- Add unit tests for `parse_args` covering `--format`, `--prom-out`, `--html-out`, `--bench-logs`, `--bench-sql`, and invalid flag combinations.
- Add JSON config validation diagnostics reporting the failing host/source index and field name.
- Expand `render_markdown` and `render_prom` exporter edge-case tests (empty `voci`, `null` baseline fields, special label characters).

## Medium Term

- Optional localized output mode (English alongside existing Italian keys) behind an opt-in config flag without breaking dashboard schemas.
- Improve heuristic path redaction for configurable locale/wordlists while keeping false-positive collapse low.
- Support configurable per-host SSH timeout (currently fixed at 25 s) and max log lines per source (currently 60,000).
- Investigate read-only PostgreSQL / MySQL socket collectors outside Docker containers.

## Non-Goals

- Installing persistent agents, kernel eBPF programs, or central TSDB stacks on target hosts.
- Storing or prompting for database passwords.
