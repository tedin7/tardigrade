---
name: tardigrade
description: Agentless read-only SSH slow-query and HTTP p95 observer in pure Blood (`0 MB` target-host agent, PII redacted before wire, cross-layer correlation, JSON/Markdown/Prometheus/HTML exporters). Use when configuring, benchmarking, or contributing to tedin7/tardigrade.
---

# tardigrade

Read-only SSH fleet observer written in pure Blood (`version: 0.2.2`, `entry: tardigrade.main`).

## Build & Run

```sh
git clone https://github.com/tedin7/tardigrade
cd tardigrade
blood build --release tardigrade.main -o tardigrade
./tardigrade --config config.json
./tardigrade --config config.json --prom-out metrics.prom --html-out report.html
./tardigrade --config config.json --format markdown
./tardigrade --config config.json --show web-1
```

Built-in benchmarks:
```sh
./tardigrade --bench-logs nginx_1m.log
./tardigrade --bench-sql sql_200k.log
```

## Capabilities & Privacy Invariants

- `caps`: `[.Env, .Fs, .Stdio, .Process, .Clock]`
- Zero passwords read, typed, or stored; containers queried via `docker exec` read-only.
- PII, tokens, SQL literals, and Redis key suffixes redacted on the host before crossing SSH.
- Keys and report messages in JSON output are Italian (`fonti`, `voci`, `correlazioni`, `stato`: `ok`/`attenzione`/`critico`).

## Source Map

Inspect signatures anytime with `blood map --sig`.

- `src/main.blood`: `parse_args`, `main`
- `src/config.blood`: `SourceSpec`, `HostSpec`, `Config`, `BadConfig`, `parse_config`, `ssh_name`, `source_id`
- `src/judge.blood`: `Thresholds`, `State`, `Verdict`, `judge`, `status_text`
- `src/export.blood`: `html_esc`, `render_prom`, `render_markdown`, `render_html`
- Sources: `postgres.blood`, `mysql.blood`, `clickhouse.blood`, `mongo.blood`, `redis.blood`, `pages.blood`
- Redaction: `scrub.blood`, `routes.blood`

## Verify

```sh
blood check --all-errors
blood lint
BLOOD_NO_VERDICT_CACHE=1 blood test
```
