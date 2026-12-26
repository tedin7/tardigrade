#!/usr/bin/env python3
"""Reproducible cross-language benchmark runner for tardigrade v0.2.0.

Runs each engine 1x warmup + Nx timed (default 3) against:
  1. nginx_1m.log  (1,000,000 Nginx combined-with-rt= lines)
  2. sql_200k.log  (200,000 SQL queries incl. 2,000 adversarial 8-16 KB literals)

Measures parse_ms, wall_ms, throughput (items/sec, ns/item, MiB/s), peak RSS
(via /usr/bin/time -v), and verifies 100% parity against *.truth.json.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

TIME_BIN = "/usr/bin/time"
RSS_RE = re.compile(r"Maximum resident set size \(kbytes\):\s*(\d+)")
BENCH_DIR = Path(__file__).resolve().parent
DEFAULT_WORK = Path("/tmp/tardigrade-bench")
DEFAULT_TARDIGRADE = Path("/tmp/tardigrade-v02")


def compile_competitors(work_dir: Path) -> None:
    """Compile C, Go, and Rust competitors into work_dir if missing or older than source."""
    work_dir.mkdir(parents=True, exist_ok=True)
    comp = BENCH_DIR / "competitors"

    c_src = comp / "c_bench.c"
    c_bin = work_dir / "c_bench"
    if not c_bin.exists() or c_bin.stat().st_mtime < c_src.stat().st_mtime:
        print("Compiling c_bench (gcc -O3 -march=native)...")
        subprocess.run(["gcc", "-O3", "-march=native", "-o", str(c_bin), str(c_src)], check=True)

    go_src = comp / "go_bench.go"
    go_bin = work_dir / "go_bench"
    if shutil.which("go") and (not go_bin.exists() or go_bin.stat().st_mtime < go_src.stat().st_mtime):
        print("Compiling go_bench (go build)...")
        subprocess.run(["go", "build", "-o", str(go_bin), str(go_src)], check=True)

    cargo = shutil.which("cargo") or "/root/.cargo/bin/cargo"
    rs_manifest = comp / "rust_bench" / "Cargo.toml"
    rs_src = comp / "rust_bench" / "src" / "main.rs"
    rs_bin = work_dir / "rust_bench"
    if Path(cargo).exists() and (not rs_bin.exists() or rs_bin.stat().st_mtime < rs_src.stat().st_mtime):
        print("Compiling rust_bench (cargo build --release --offline -C target-cpu=native)...")
        env = os.environ.copy()
        env["RUSTFLAGS"] = "-C target-cpu=native"
        cargo_bin_dir = str(Path(cargo).parent)
        env["PATH"] = f"{cargo_bin_dir}:{env.get('PATH', '')}"
        target_dir = work_dir / "rust-target"
        subprocess.run(
            [cargo, "build", "--release", "--offline", "--manifest-path", str(rs_manifest), "--target-dir", str(target_dir)],
            env=env,
            check=True,
        )
        shutil.copy2(target_dir / "release" / "rust_bench", rs_bin)


def discover_engines(work_dir: Path, tardigrade_bin: Optional[Path]) -> List[Tuple[str, str, List[str], List[str]]]:
    """Return (engine_id, label, logs_cmd_prefix, sql_cmd_prefix)."""
    engines: List[Tuple[str, str, List[str], List[str]]] = []
    comp = BENCH_DIR / "competitors"

    if tardigrade_bin is None and DEFAULT_TARDIGRADE.exists() and os.access(DEFAULT_TARDIGRADE, os.X_OK):
        tardigrade_bin = DEFAULT_TARDIGRADE
    if tardigrade_bin is not None and tardigrade_bin.exists() and os.access(tardigrade_bin, os.X_OK):
        engines.append((
            "tardigrade-blood",
            "Blood (`tardigrade` v0.2.0)",
            [str(tardigrade_bin), "--bench-logs"],
            [str(tardigrade_bin), "--bench-sql"],
        ))

    c_bin = work_dir / "c_bench"
    if c_bin.exists():
        engines.append(("c-gcc-o3", "C (`gcc -O3 -march=native`)", [str(c_bin), "--logs"], [str(c_bin), "--sql"]))

    rs_bin = work_dir / "rust_bench"
    if rs_bin.exists():
        engines.append(("rust1.90-regex", "Rust 1.90 (`regex` DFA/PikeVM)", [str(rs_bin), "--logs"], [str(rs_bin), "--sql"]))

    go_bin = work_dir / "go_bench"
    if go_bin.exists():
        engines.append(("go1.24-re2", "Go 1.24 (RE2 `regexp`)", [str(go_bin), "--logs"], [str(go_bin), "--sql"]))

    pl_script = comp / "perl_bench.pl"
    if shutil.which("perl") and pl_script.exists():
        engines.append(("perl5-regex", "Perl 5.40 (pgBadger-style regex)", ["perl", str(pl_script), "--logs"], ["perl", str(pl_script), "--sql"]))

    py_script = comp / "python_bench.py"
    engines.append(("python3.14-re", "Python 3.14 (stdlib `re`)", [sys.executable, str(py_script), "--logs"], [sys.executable, str(py_script), "--sql"]))

    return engines


def warmup_cache(path: Path) -> None:
    with path.open("rb") as f:
        while f.read(4 * 1024 * 1024):
            pass


def run_once(cmd: List[str], timeout_s: float) -> Tuple[Optional[dict], float, Optional[int], Optional[str]]:
    full_cmd = [TIME_BIN, "-v", *cmd] if Path(TIME_BIN).exists() else cmd
    t0 = time.perf_counter_ns()
    try:
        proc = subprocess.run(full_cmd, capture_output=True, text=True, timeout=timeout_s, check=False)
    except subprocess.TimeoutExpired:
        return None, timeout_s * 1000.0, None, f"TIMEOUT>{timeout_s}s"
    wall_ms = (time.perf_counter_ns() - t0) / 1e6

    rss_kb: Optional[int] = None
    m = RSS_RE.search(proc.stderr)
    if m:
        rss_kb = int(m.group(1))

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip().splitlines()
        return None, wall_ms, rss_kb, f"RC={proc.returncode}: {err[-1] if err else 'unknown'}"

    payload: Optional[dict] = None
    for line in reversed(proc.stdout.strip().splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                payload = json.loads(line)
                break
            except json.JSONDecodeError:
                pass
    if payload is None:
        return None, wall_ms, rss_kb, "NO_JSON_OUTPUT"
    return payload, wall_ms, rss_kb, None


def check_parity(payload: dict, truth: dict, keys: Tuple[str, ...]) -> Tuple[bool, str]:
    mismatches = []
    for k in keys:
        got = payload.get(k)
        exp = truth.get(k)
        if got != exp:
            mismatches.append(f"{k}:{got}!={exp}")
    return (len(mismatches) == 0), ("PASS" if not mismatches else ",".join(mismatches))


def bench_suite(
    suite_name: str,
    corpus: Path,
    truth_path: Path,
    count_key: str,
    parity_keys: Tuple[str, ...],
    engines: List[Tuple[str, str, List[str]]],
    runs: int,
    timeout_s: float,
) -> List[dict]:
    truth = json.loads(truth_path.read_text(encoding="utf-8"))
    items = int(truth[count_key])
    total_bytes = int(truth["bytes"])
    mb = total_bytes / (1024 * 1024)

    print(f"\n=== {suite_name}: {corpus} ({items:,} {count_key}, {mb:.2f} MiB) ===")
    print("Truth: " + " ".join(f"{k}={truth[k]}" for k in parity_keys))
    warmup_cache(corpus)

    results: List[dict] = []
    for name, label, prefix in engines:
        cmd = [*prefix, str(corpus)]
        wp, _, _, werr = run_once(cmd, timeout_s)
        if werr is not None:
            print(f"  [{name:18s}] ERROR: {werr}")
            results.append({"suite": suite_name, "engine": name, "label": label, "status": werr, "parity_ok": False})
            continue
        ok, parity_msg = check_parity(wp, truth, parity_keys)

        wall_samples: List[float] = []
        parse_samples: List[float] = []
        rss_samples: List[int] = []
        last_payload = wp
        err: Optional[str] = None
        for _ in range(runs):
            p, wall_ms, rss_kb, rerr = run_once(cmd, timeout_s)
            if rerr is not None:
                err = rerr
                break
            wall_samples.append(wall_ms)
            if p is not None:
                last_payload = p
                if "parse_ms" in p:
                    parse_samples.append(float(p["parse_ms"]))
            if rss_kb is not None:
                rss_samples.append(rss_kb)

        if err is not None:
            print(f"  [{name:18s}] ERROR: {err}")
            results.append({"suite": suite_name, "engine": name, "label": label, "status": err, "parity_ok": False})
            continue

        med_wall_ms = statistics.median(wall_samples)
        med_parse_ms = statistics.median(parse_samples) if parse_samples else med_wall_ms
        med_rss_kb = int(statistics.median(rss_samples)) if rss_samples else 0
        rate = items / (med_parse_ms / 1000.0) if med_parse_ms > 0 else 0.0
        ns_item = (med_parse_ms * 1e6) / items if items > 0 else 0.0
        mib_s = mb / (med_parse_ms / 1000.0) if med_parse_ms > 0 else 0.0

        row: Dict[str, object] = {
            "suite": suite_name,
            "engine": name,
            "label": label,
            "status": parity_msg,
            "parity_ok": ok,
            "runs": runs,
            "wall_ms_median": round(med_wall_ms, 2),
            "parse_ms_median": round(med_parse_ms, 2),
            "items_per_sec": round(rate),
            "ns_per_item": round(ns_item, 1),
            "mib_per_sec": round(mib_s, 1),
            "peak_rss_kb": med_rss_kb,
        }
        for k in parity_keys:
            row[k] = last_payload.get(k)
        results.append(row)
        print(
            f"  [{name:18s}] {parity_msg:5s} | parse={med_parse_ms:9.2f} ms "
            f"(wall={med_wall_ms:9.2f} ms) | {rate:11,.0f}/s | {ns_item:8.1f} ns | "
            f"{mib_s:7.1f} MiB/s | RSS={med_rss_kb/1024:6.2f} MiB"
        )
    return results


def render_markdown(all_results: List[dict]) -> str:
    lines: List[str] = []
    suites: List[str] = []
    for r in all_results:
        if r["suite"] not in suites:
            suites.append(r["suite"])
    for suite in suites:
        unit = "Lines/sec" if "Nginx" in suite else "Queries/sec"
        ns_unit = "ns/line" if "Nginx" in suite else "ns/query"
        lines.append(f"\n### {suite}\n")
        lines.append(f"| Engine | Parity | Parse (ms) | Wall (ms) | {unit} | {ns_unit} | MiB/s | Peak RSS |")
        lines.append("| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        srows = [r for r in all_results if r["suite"] == suite]
        srows.sort(key=lambda x: float(x.get("parse_ms_median", float("inf"))))
        for r in srows:
            if "parse_ms_median" not in r:
                lines.append(f"| {r['label']} | {r['status']} | — | — | — | — | — | — |")
                continue
            lines.append(
                f"| {r['label']} | {r['status']} | {r['parse_ms_median']:.2f} | "
                f"{r['wall_ms_median']:.2f} | {r['items_per_sec']:,} | "
                f"{r['ns_per_item']:.1f} | {r['mib_per_sec']:.1f} | "
                f"{r['peak_rss_kb']/1024:.2f} MiB |"
            )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run tardigrade cross-language benchmarks")
    parser.add_argument("--work-dir", default=str(DEFAULT_WORK))
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--only", choices=["logs", "sql", "all"], default="all")
    parser.add_argument("--engine", action="append", help="Filter engine id (repeatable)")
    parser.add_argument("--tardigrade-bin", help="Path to tardigrade binary (auto-detects /tmp/tardigrade-v02)")
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument("--out-json", default="")
    args = parser.parse_args()

    work_dir = Path(args.work_dir)
    if not args.no_build:
        compile_competitors(work_dir)

    tg_bin = Path(args.tardigrade_bin) if args.tardigrade_bin else None
    engines = discover_engines(work_dir, tg_bin)
    if args.engine:
        want = set(args.engine)
        engines = [e for e in engines if e[0] in want]

    all_results: List[dict] = []
    if args.only in ("logs", "all"):
        log_engines = [(n, lbl, lc) for n, lbl, lc, _ in engines]
        all_results.extend(
            bench_suite(
                "1M Nginx Combined-with-rt= Corpus",
                work_dir / "nginx_1m.log",
                work_dir / "nginx_1m.truth.json",
                "lines",
                ("lines", "bytes", "kept", "routes", "top_p95_ms"),
                log_engines,
                args.runs,
                args.timeout,
            )
        )
    if args.only in ("sql", "all"):
        sql_engines = [(n, lbl, sc) for n, lbl, _, sc in engines]
        all_results.extend(
            bench_suite(
                "200k SQL + 2k Adversarial 8-16 KB Corpus",
                work_dir / "sql_200k.log",
                work_dir / "sql_200k.truth.json",
                "queries",
                ("queries", "bytes", "unique_shapes"),
                sql_engines,
                args.runs,
                args.timeout,
            )
        )

    md = render_markdown(all_results)
    print(md)
    out_json = Path(args.out_json) if args.out_json else (work_dir / "results.json")
    out_json.write_text(json.dumps(all_results, indent=2) + "\n", encoding="utf-8")
    print(f"Saved JSON results to {out_json}")

    all_ok = all(r.get("parity_ok", False) for r in all_results)
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
