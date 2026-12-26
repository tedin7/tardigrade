# tardigrade Cross-Language Benchmark Suite

Apples-to-apples, parity-verified benchmark suite comparing `tardigrade` (Blood) against Python, Perl, Go, Rust, and C on:

1. **`nginx_1m.log`** — 1,000,000 deterministic Nginx combined-with-`rt=` lines (normal routes, PII paths like `/users/<name>`, `/reset/<token>`, `/it/stazione/<slug>`, `/api/v1/orders/<id>?token=...`, bots, static assets, `499`/`101`, `/ws`/`/sse`/`/stream`).
2. **`sql_200k.log`** — 200,000 deterministic SQL queries (`SELECT`/`JOIN`/`INSERT`/`UPDATE`, `IN (...)`, `$tag$...$tag$` dollar-quotes, `/* ... */` and `--` comments, plus 2,000 adversarial 8–16 KB string-literal queries to stress ReDoS/regex engines).

## Competitors

| File | Ecosystem | Engine Model |
| :--- | :--- | :--- |
| `competitors/python_bench.py` | Python 3.14 | CPython backtracking `re` (models Python log/SQL parsers) |
| `competitors/perl_bench.pl` | Perl 5.40 | Perl 5 regex engine (models `pgBadger`) |
| `competitors/go_bench.go` | Go 1.24 | Stdlib `regexp` RE2 linear-time engine (models Grafana Alloy / Beszel / Coroot) |
| `competitors/rust_bench/` | Rust 1.90 (`--release`, `-C target-cpu=native`) | `regex` crate (DFA/PikeVM) + BLAKE3 |
| `competitors/c_bench.c` | C (`gcc -O3 -march=native`) | Hand-tuned byte scanner + open-addressing hash tables + BLAKE3 (hard C baseline) |

Generated corpora, truth files, and compiled binaries live under `/tmp/tardigrade-bench/` (never committed).

## Exact Canonical Rules (100% Parity Required)

Every competitor MUST match `*.truth.json` verbatim, mirroring `src/bench_mode.blood`, `src/routes.blood`, `src/scrub.blood`, `src/tables.blood`, and `src/bytes.blood`:

- **Nginx logs (`--logs` / `--bench-logs`):**
  - Drop lines `< 20` bytes, statuses `499`/`101`, missing ` rt=`, static assets (`.js`, `.css`, `.png`, `.jpg`, `.svg`, `.ico`, `.woff2`, `.map`, `.webp`, `.avif`), streams (`/ws`, `/sse`, `/stream`), and bot lines (`bot`, `crawl`, `spider`, `curl`, `python`, `wget`, `headless`, `scanner`, full-line case-insensitive).
  - Parse `rt=` to truncated integer milliseconds (`whole*1000 + first 3 frac digits`).
  - Redact route segments: max 6 segments (`...` overflow), digits/`>32` chars/non-`[a-z_.-]`/disallowed dot-ext/opaque (`len>=12`, no `-`/`_`, hex or consonant run `>=6` or `vowels*4 < len`) → `{x}`, plus segment immediately following a PII/secret/place word (unless it is a verb or another trigger word).
  - Aggregate `ms` per redacted route; for routes with `>= 5` samples compute `rank = (n*95 + 99) // 100`, `p95 = sorted[rank - 1]`, report `kept`, `routes`, `top_p95_ms`.
- **SQL (`--sql` / `--bench-sql`):**
  - `scrub_sql`: replace `'...'` (handling `\` and `''`), `$tag$...$tag$` (not `$1`), and standalone numeric literals (`alnum` + `.`) with `?`; preserve `"..."` and `$1`; strip `/* ... */` and `-- ...` comments into collapsed spaces; trim.
  - `query_identity`: first 700 chars, replace `$<digits>` with `?`, collapse `?, ?`, `?,?`, `(?), (?)`, `(?),(?)` iteratively.
  - Compute `query_title` (full 400-char / `table_reads` logic) for fair work parity.
  - Fingerprint `bench/pg\nquery\n<identity>` with standard BLAKE3 (first 6 bytes as 12 lowercase hex chars) and report `unique_shapes`.

## Reproduce

```bash
# 1. Generate deterministic corpora + ground truth JSON
python3 bench/gen_corpus.py --out-dir /tmp/tardigrade-bench

# 2. Compile C, Go, and Rust competitors
gcc -O3 -march=native -o /tmp/tardigrade-bench/c_bench bench/competitors/c_bench.c
go build -o /tmp/tardigrade-bench/go_bench bench/competitors/go_bench.go
RUSTFLAGS="-C target-cpu=native" cargo build --release --offline \
  --manifest-path bench/competitors/rust_bench/Cargo.toml \
  --target-dir /tmp/tardigrade-bench/rust-target
cp /tmp/tardigrade-bench/rust-target/release/rust_bench /tmp/tardigrade-bench/rust_bench

# 3. Run benchmark (1x warmup + 3x timed median, checks strict parity + Peak RSS)
python3 bench/run_bench.py --work-dir /tmp/tardigrade-bench --runs 3

# 4. Include tardigrade binary (auto-detected if /tmp/tardigrade-v02 exists)
python3 bench/run_bench.py --work-dir /tmp/tardigrade-bench --runs 3 --tardigrade-bin /tmp/tardigrade-v02
```
