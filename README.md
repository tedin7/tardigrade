[![tardigrade — Read-only SSH slow-query and HTTP p95 observer in pure Blood](site/headline.png)](https://tedin7.github.io/tardigrade/)

# tardigrade

[![CI](https://github.com/tedin7/tardigrade/actions/workflows/ci.yml/badge.svg)](https://github.com/tedin7/tardigrade/actions/workflows/ci.yml)

[Live Site](https://tedin7.github.io/tardigrade/) · [Roadmap](docs/ROADMAP.md) · [Join with an agent](JOIN.md) · [Contributing](CONTRIBUTING.md) · [Skill](skills/tardigrade/SKILL.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md) · [llms.txt](llms.txt)

<p align="center">
  <a href="https://tedin7.github.io/tardigrade/">
    <picture>
      <source srcset="site/demo.webp" type="image/webp">
      <img src="site/headline.png" width="800" alt="tardigrade live demo preview">
    </picture>
  </a>
</p>

Finds the slow queries and slow pages of your sites before they become errors. Written in [Blood](https://github.com/anomalyco/blood).

One run reads every host at once over ssh, **read only**, and writes one JSON file that a dashboard can show. Run it from a timer every 10 minutes. It installs nothing on the hosts.

This is an independent project, not part of Blood. It was written with AI assistance.

## You need | You write

| You need | You write |
|---|---|
| Fleet scan to JSON + &lt;2 MB state | `./tardigrade --config config.json` |
| Prometheus + XSS-safe HTML export | `./tardigrade --config config.json --prom-out metrics.prom --html-out report.html` |
| Markdown digest to stdout | `./tardigrade --config config.json --format markdown` |
| Dry-run remote SSH script | `./tardigrade --config config.json --show web-1` |
| Built-in SQL / Nginx benchmarks | `./tardigrade --bench-sql sql_200k.log` / `--bench-logs nginx_1m.log` |

### Agent Skill & Help Build It

```sh
npx skills add tedin7/tardigrade
```

```text
Clone https://github.com/tedin7/tardigrade, read JOIN.md, docs/ROADMAP.md, and llms.txt, pick an open good first issue, preserve read-only SSH and PII redaction invariants, run blood check --all-errors && blood lint && BLOOD_NO_VERDICT_CACHE=1 blood test, and open a PR.
```

## What it reads

| Source (`kind`) | How | What you get |
|---|---|---|
| `postgres` | `pg_stat_statements` deltas, `pg_stat_activity`, `pg_blocking_pids`, `pg_stat_user_tables`, `pg_stat_user_indexes`, `pg_stat_database`, `pg_stat_replication` | slow queries, connection pressure, live blocking locks & idle-in-tx sessions (a snapshot exporter of a backup only after 3 hours), stale statistics, dead-tuple bloat, XID wraparound age, unused indexes (`>= 16 MB` after 24h uptime), low buffer cache hit ratio, replication lag |
| `mysql` | `performance_schema.events_statements_summary_by_digest`, `Threads_connected` | slow query deltas and connection pressure (MySQL / MariaDB) |
| `clickhouse` | `system.query_log` of the window | slow queries with exact p95 and max |
| `mongo` | "Slow query" lines of `docker logs` | shapes of slow operations (field names only, never values) + optional connections |
| `redis` | `SLOWLOG GET` | slow commands, with key patterns |
| `pagine` | access logs that record a request time (text with `rt=`, `duration=` or `urt=`, or JSON with `request_time`) | p95, mean and worst per route with automatic PII/token redaction + `copytruncate` rotation safety |

### Cross-Layer Correlation & Portable Outputs (v0.2.0)

- **Zero-eBPF Cross-Layer Correlation (`correlazioni`):** When a site has both a slow HTTP endpoint (`pagine`) and a simultaneous warning/critical DB query, lock, or connection pressure in the same 10-minute window, `tardigrade` automatically correlates them without eBPF, agents, or a central TSDB.
- **Portable Exporters (Zero Daemon):** Export directly to JSON (default), Markdown (`--format markdown`), Prometheus textfile collector (`--prom-out FILE` / `--format prom`), or self-contained XSS-safe HTML (`--html-out FILE` / `--format html`).
- **Built-in Benchmark Mode:** `--bench-logs FILE` and `--bench-sql FILE` for reproducible cross-language comparisons (see `bench/`).

Databases are containers reached with `docker exec`, with the logins the container already has. No password is read, typed or stored: a server that asks for one is left alone and said so in a note. Mongo connections are asked only with `"connections": true`, for a server that answers without a login.

A missing table or extension is checked before it is queried, so a run does not leave errors in the server's own logs.

## Use

```sh
blood build --release tardigrade.main -o tardigrade
./tardigrade --config config.json                                   # writes JSON output + <2 MB state
./tardigrade --config config.json --prom-out metrics.prom --html-out report.html
./tardigrade --config config.json --format markdown                 # print Markdown summary to stdout
./tardigrade --config config.json --show web-1                      # prints the script for web-1 and runs nothing
./tardigrade --bench-logs nginx_1m.log                              # benchmark Nginx log parser + PII redaction
./tardigrade --bench-sql sql_200k.log                               # benchmark SQL scrubber + BLAKE3 fingerprinting
```

See `config.example.json`. `ssh` is an alias of your ssh config (default: the host `name`), or `local`. Exit status: 0 done (even if some source was not read, or another run is still going), 1 a file could not be read or written, 2 bad arguments.

Runs that share a state file never overlap: the second one says so and exits 0. A lock left by a killed run expires after 2 minutes.

Capabilities: `Env`, `Fs`, `Stdio`, `Process`, `Clock`. On the hosts it needs a shell, `docker`, `awk` and `gzip`.

## The output

Keys and messages are in Italian. `fonti` lists every source with `ok`, `errore` or `nota`. `voci` lists what is slow: every `critico` and `attenzione`, plus the 5 `ok` that took most time in each source, 400 at most. A missing value is `null`, never 0.

Titles have fixed forms, so a page can rely on them:

| What | `titolo` |
|---|---|
| query | the SQL with `?` for values, 400 characters at most; a longer one keeps its beginning, then `(...) FROM a JOIN b` with the tables it reads |
| mongo | `db.collection op {fields}`, then `[plan]` when mongo logs it; `{fields}` is absent when the command filters on nothing |
| page | `/route/{x}`, one placeholder for numbers, codes and names; `/categoria NAME` for a log that records categories |
| stale statistics | `Statistiche vecchie: schema.table` |
| connections | `Connessioni al database` |

`solo_lente: true` marks entries from a slow log (mongo, redis): `chiamate`, `media_ms` and `totale_s` count only the operations the server logged as slow, and `quota_pct` is `null`.

`prima_ms`, `volte` and `andamento` compare the mean for queries and the p95 for pages. `prima_ms` stays `null` until 24 hours have been measured. `dal` is since when the entry has had its present `stato`.

A source that could not be read in full (a command that failed or ran out of time, an SQL error) has `ok: false` and nothing about it moves: the next run reads the same window again. A `nota` says when only part was read. The report is written before the state.

The state file stays under about 2 MB: 900 causes with a week of hourly means, and 1,500 queries of counters per database besides those with a text.

## Thresholds

All in `src/judge.blood`; any of them can be set under `thresholds` in the config.

| | attenzione | critico |
|---|---|---|
| query | mean >= 1 s with >= 5 calls, or >= 2x usual, mean >= 200 ms and >= 5 calls | mean >= 5 s with >= 5 calls, or >= 4x usual, mean >= 1 s, >= 10% of the time and >= 5 calls |
| mongo | >= 5 slow in the window, mean >= 100 ms | >= 20 slow, mean >= 5 s |
| redis | >= 5 slow with mean >= 1 s, or >= 50 slow | >= 20 slow, mean >= 5 s |
| page | p95 >= 2 s with >= 20 requests | p95 >= 5 s with >= 50 requests, or >= 4x usual, p95 >= 2 s and >= 20 requests |
| connections | >= 70% of the maximum | >= 85% |
| statistics | table >= 50,000 rows with > 20% changed | never |

## Privacy

Nothing that names a person is written. Query texts lose literals and comments. Redis keys keep the word before the first `:`; a key without one is `{x}`. Mongo gives field names, not values. Paths lose the query string on the host itself; numbers, codes, long random words, what follows a word about people or secrets (`users`, `utenti`, `benutzer`, `reset`, `token`, `verify`, `invite`, `share` and more), and places with many different words become `{x}`; add your own words with `"name_words": ["..."]`; a route asked fewer than 5 times is never written.

This is a heuristic for paths: a name written as one plain lowercase word, in a place with few different words and not after a word like `player` or `user`, would stay. Right after the language or the API version a site keeps up to 40 section names; deeper, up to 8.

A table is as large as the bigger of the rows PostgreSQL's counters have seen and the rows its planner knows: a restart zeroes the first, not the second. It is "never analyzed" only when the planner has no statistics for it, whatever the dates say.

A log that is copied aside and emptied (`copytruncate`) is finished from its `.1` copy. One that is renamed and compressed at once loses the lines written since the last run: the source then says it was read in part.

## Limits

- The first run reports no PostgreSQL query: there is nothing to subtract from yet.
- A query outside the 200 heaviest and 100 slowest has no text; it is shown by its `queryid`.
- Only `SELECT`, `INSERT`, `UPDATE`, `DELETE`, `WITH` and `MERGE` count: `VACUUM`, `ANALYZE`, `CREATE INDEX`, `COPY` (pg_dump) and monitoring queries do not. Other night jobs can be left out with `ignore`.
- Requests of bots are not counted when the log tells them apart (`keep_bots` counts them).
- At most 60,000 log lines per source and run; a note says when part of a window was left out.
- A query that was not among the kept counters is measured from the run after it enters them.
- A host that does not answer in 25 s is marked not read.

## Benchmarks (`bench/`)

Parity-verified 3× warm median on Linux x86_64 AVX2 (see [`bench/README.md`](bench/README.md)):

### 200,000 SQL Queries + 2,000 Adversarial 8–16 KB Literals (46.8 MiB, 100% Parity)

| Engine | Queries/s | Parse (ms) | Peak RSS | vs `tardigrade` |
|---|---:|---:|---:|---:|
| **Blood (`tardigrade` v0.2.0)** | **330,961** | **604.3** | **49.1 MiB** | **1.0× (#1)** |
| Go 1.24 (RE2 `regexp`) | 215,111 | 929.8 | 90.3 MiB | 1.5× slower |
| Rust 1.90 (`regex` DFA) | 180,880 | 1,105.7 | 48.9 MiB | 1.8× slower |
| C (`gcc -O3 -march=native`) | 174,085 | 1,148.9 | 48.3 MiB | 1.9× slower |
| Perl 5.40 (`pgBadger`-style) | 3,396 | 58,889.1 | 55.3 MiB | **97.4× slower** |
| Python 3.14 (`re`) | 3,142 | 63,661.0 | 118.1 MiB | **105.3× slower** |

### 1,000,000 Nginx Combined-with-`rt=` Lines + PII Redaction + Exact p95 (196.9 MiB, 100% Parity)

| Engine | Lines/s | Parse (ms) | Peak RSS | vs `tardigrade` |
|---|---:|---:|---:|---:|
| C (`gcc -O3 -march=native`) | 273,810 | 3,652.2 | 204.1 MiB | 1.6× faster |
| **Blood (`tardigrade` v0.2.0)** | **170,091** | **5,879.2** | **207.4 MiB** | **1.0× (#2, beats Rust)** |
| Rust 1.90 (`regex` DFA) | 169,827 | 5,888.4 | 208.6 MiB | 1.0× |
| Perl 5.40 (`pgBadger`-style) | 19,448 | 51,420.2 | 229.1 MiB | **8.7× slower** |
| Python 3.14 (`re`) | 16,224 | 61,638.3 | 472.4 MiB | **10.5× slower** |
| Go 1.24 (RE2 `regexp`) | 11,308 | 88,432.6 | 397.1 MiB | **15.0× slower** |

### Real-World Fleet Footprint vs Incumbents

| Tool | Target-Host Resident RAM | Binary / Install Footprint | Target-Host Agent Needed? | On-Host PII Redaction | Multi-DB + HTTP p95 Correlation |
|---|---|---|---|---|---|
| **`tardigrade` v0.2.0** | **0 MB** *(15.8 MiB ephemeral on scanner)* | **1.4 MB binary + 563 KB state** | **No (read-only SSH)** | **Yes (before wire)** | **Yes (zero TSDB / zero eBPF)** |
| Datadog Agent + DBM | ~130+ MB RSS | 830–880 MB install | Yes (`root` daemon + DB user) | Optional module | Paid SaaS ($70+/host/mo) |
| Grafana Alloy + exporters | ~218–420 MB RSS | 421 MB binary | Yes (daemon + DSNs) | Manual relabeling | Needs Prometheus + Loki + Tempo |
| Netdata | 100–200 MB RAM | ~4 GiB default dbengine | Yes (daemon on :19999) | No | Partial |
| Percona PMM v3 | 100–200 MB / DB | 100 MB + 1 GB cache + 8 GB server | Yes (`pmm-client` + TLS) | Query scrub only | DB only (no Nginx p95) |
| Coroot | 100–300 MB node-agent | Privileged eBPF + Prometheus + CH | Yes (`--privileged --pid host`) | Partial | Yes (requires eBPF + ClickHouse) |
| Beszel | ~18–118 MB PSS | 11 MB binary + Hub | Yes (daemon on :45876) | N/A | No DB query monitoring |
