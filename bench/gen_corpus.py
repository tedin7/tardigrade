#!/usr/bin/env python3
"""Generate deterministic, parity-verified corpora + ground truth for tardigrade benchmarks.

Outputs (under --out-dir, default /tmp/tardigrade-bench):
  1. nginx_1m.log        (1,000,000 Nginx combined-with-rt= lines)
  2. nginx_1m.truth.json (exact canonical ground truth matching src/bench_mode.blood)
  3. sql_200k.log        (200,000 SQL queries incl. 2,000 adversarial 8-16 KB literals)
  4. sql_200k.truth.json (exact canonical ground truth matching src/bench_mode.blood)

All names, IPs (RFC 5737), domains (example.com/org), and literals are 100% synthetic.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import struct
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Minimal pure-Python BLAKE3 (matches Rust/Blood std.hash.blake3 exactly)
# ---------------------------------------------------------------------------

_B3_IV = (
    0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
    0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
)
_B3_MSG_PERM = (2, 6, 3, 10, 7, 0, 4, 13, 1, 11, 12, 5, 9, 14, 15, 8)
_B3_CHUNK_START = 1
_B3_CHUNK_END = 2
_B3_PARENT = 4
_B3_ROOT = 8
_MASK32 = 0xFFFFFFFF


def _rotr32(x: int, n: int) -> int:
    return ((x >> n) | (x << (32 - n))) & _MASK32


def _b3_g(state: List[int], a: int, b: int, c: int, d: int, mx: int, my: int) -> None:
    sa = (state[a] + state[b] + mx) & _MASK32
    sd = _rotr32(state[d] ^ sa, 16)
    sc = (state[c] + sd) & _MASK32
    sb = _rotr32(state[b] ^ sc, 12)
    sa = (sa + sb + my) & _MASK32
    sd = _rotr32(sd ^ sa, 8)
    sc = (sc + sd) & _MASK32
    sb = _rotr32(sb ^ sc, 7)
    state[a], state[b], state[c], state[d] = sa, sb, sc, sd


def _b3_round(state: List[int], m: List[int]) -> None:
    _b3_g(state, 0, 4, 8, 12, m[0], m[1])
    _b3_g(state, 1, 5, 9, 13, m[2], m[3])
    _b3_g(state, 2, 6, 10, 14, m[4], m[5])
    _b3_g(state, 3, 7, 11, 15, m[6], m[7])
    _b3_g(state, 0, 5, 10, 15, m[8], m[9])
    _b3_g(state, 1, 6, 11, 12, m[10], m[11])
    _b3_g(state, 2, 7, 8, 13, m[12], m[13])
    _b3_g(state, 3, 4, 9, 14, m[14], m[15])


def _b3_compress(cv: List[int], block: bytes, block_len: int, counter: int, flags: int) -> List[int]:
    if len(block) < 64:
        block = block + b"\x00" * (64 - len(block))
    m = list(struct.unpack("<16I", block))
    state = list(cv) + list(_B3_IV[:4]) + [
        counter & _MASK32,
        (counter >> 32) & _MASK32,
        block_len,
        flags,
    ]
    for r in range(7):
        _b3_round(state, m)
        if r < 6:
            m = [m[i] for i in _B3_MSG_PERM]
    for i in range(8):
        state[i] ^= state[i + 8]
        state[i + 8] ^= cv[i]
    return state


def blake3_hex12(data: bytes) -> str:
    """Return first 6 bytes (12 lowercase hex chars) of standard BLAKE3(data)."""
    if len(data) <= 1024:
        cv = list(_B3_IV)
        n = len(data)
        if n == 0:
            out = _b3_compress(cv, b"", 0, 0, _B3_CHUNK_START | _B3_CHUNK_END | _B3_ROOT)
            return struct.pack("<2I", out[0], out[1])[:6].hex()
        pos = 0
        block_idx = 0
        while pos < n:
            blk = data[pos:pos + 64]
            flags = 0
            if block_idx == 0:
                flags |= _B3_CHUNK_START
            if pos + 64 >= n:
                flags |= _B3_CHUNK_END | _B3_ROOT
            out = _b3_compress(cv, blk, len(blk), 0, flags)
            cv = out[:8]
            pos += 64
            block_idx += 1
        return struct.pack("<2I", cv[0], cv[1])[:6].hex()

    # Multi-chunk general path
    cv_stack: List[List[int]] = []

    def add_chunk_cv(new_cv: List[int], total_chunks: int) -> None:
        while (total_chunks & 1) == 0:
            left = cv_stack.pop()
            block = struct.pack("<8I8I", *(left + new_cv))
            new_cv = _b3_compress(list(_B3_IV), block, 64, 0, _B3_PARENT)[:8]
            total_chunks >>= 1
        cv_stack.append(new_cv)

    chunks = (len(data) + 1023) // 1024
    for c_idx in range(chunks):
        chunk = data[c_idx * 1024:(c_idx + 1) * 1024]
        is_last = c_idx == chunks - 1
        cv = list(_B3_IV)
        pos = 0
        while pos < len(chunk):
            blk = chunk[pos:pos + 64]
            flags = 0
            if pos == 0:
                flags |= _B3_CHUNK_START
            if pos + 64 >= len(chunk):
                flags |= _B3_CHUNK_END
                if is_last and not cv_stack:
                    flags |= _B3_ROOT
            out = _b3_compress(cv, blk, len(blk), c_idx, flags)
            cv = out[:8]
            pos += 64
        if not is_last:
            add_chunk_cv(cv, c_idx + 1)
        else:
            new_cv = cv
            while len(cv_stack) > 1:
                left = cv_stack.pop()
                block = struct.pack("<8I8I", *(left + new_cv))
                new_cv = _b3_compress(list(_B3_IV), block, 64, 0, _B3_PARENT)[:8]
            left = cv_stack.pop()
            block = struct.pack("<8I8I", *(left + new_cv))
            out = _b3_compress(list(_B3_IV), block, 64, 0, _B3_PARENT | _B3_ROOT)
            return struct.pack("<2I", out[0], out[1])[:6].hex()
    raise RuntimeError("unreachable")


# ---------------------------------------------------------------------------
# Exact canonical rules mirroring src/routes.blood, src/scrub.blood, src/bench_mode.blood
# ---------------------------------------------------------------------------

ROUTE_MIN = 5
MAX_SEGMENTS = 6
IDENTITY_CHARS = 700

BOT_NEEDLES = (
    b"bot", b"crawl", b"spider", b"curl", b"python", b"wget", b"headless", b"scanner",
)
STATIC_EXTS = (
    b".js", b".css", b".png", b".jpg", b".svg", b".ico", b".woff2", b".map", b".webp", b".avif",
)
STREAM_NEEDLES = (b"/ws", b"/sse", b"/stream")
ALLOW_EXTS = (".json", ".xml", ".txt", ".php", ".html")

NAMES_WORDS = frozenset({
    "player", "players", "clan", "clans", "u", "member", "members", "team", "teams", "giocatore", "giocatori",
    "joueur", "joueurs", "spieler", "gracz", "speler", "station", "stations", "stazione", "stazioni", "gare", "gares",
    "bahnhof", "estacion", "stacja", "comune", "comuni", "commune", "city", "citta",
    "user", "users", "profile", "profiles", "account", "accounts", "utente", "utenti", "profilo", "profili",
    "benutzer", "nutzer", "profil", "konto", "utilisateur", "utilisateurs", "compte", "uzytkownik", "uzytkownicy",
    "gebruiker", "gebruikers", "profiel", "profielen",
    "reset", "token", "verify", "invite", "share", "password", "confirm", "activate", "unsubscribe", "reimposta",
    "verifica", "invito", "invita", "condividi", "zurucksetzen", "zuruecksetzen", "passwort", "verifizieren",
    "bestaetigen", "einladung", "einladen", "teilen", "reinitialiser", "reinitialisation", "verifier", "invitation",
    "inviter", "partager", "partage", "weryfikacja", "zaproszenie", "udostepnij", "herstellen", "wachtwoord",
    "verifieren", "uitnodiging", "uitnodigen", "delen",
})

VERB_WORDS = frozenset({
    "search", "list", "top", "new", "all", "me", "stats", "history", "live", "settings", "login", "logout",
    "register", "edit", "delete", "request", "session",
})


def is_opaque(word: str) -> bool:
    n = len(word)
    if n < 12 or "-" in word or "_" in word:
        return False
    vowels = 0
    run = 0
    longest = 0
    is_hex = True
    for c in word:
        if not ("a" <= c <= "f"):
            is_hex = False
        if c in "aeiouy":
            vowels += 1
            run = 0
        else:
            run += 1
            if run > longest:
                longest = run
    return is_hex or longest >= 6 or vowels * 4 < n


def segment_shape(part: str) -> str:
    if part.isascii() and part.isdigit():
        return "{x}"
    if len(part) == 2 and part[0] == "v" and "0" <= part[1] <= "9":
        return part
    if len(part) > 32:
        return "{x}"
    dots = 0
    for c in part:
        if c == ".":
            dots += 1
        elif not (("a" <= c <= "z") or c == "_" or c == "-"):
            return "{x}"
    if dots > 0 and not part.endswith(ALLOW_EXTS):
        return "{x}"
    if is_opaque(part.split(".", 1)[0]):
        return "{x}"
    return part


def names_follow(word: str) -> bool:
    if word in NAMES_WORDS:
        return True
    for part in word.replace("_", "-").split("-"):
        if part in NAMES_WORDS:
            return True
    return False


def route_of(path: str) -> str:
    bare = path.split("?", 1)[0].split("#", 1)[0]
    out: List[str] = []
    for part in bare.split("/"):
        if not part:
            continue
        if len(out) == MAX_SEGMENTS:
            out.append("...")
            break
        shape = segment_shape(part)
        named = (
            shape == part
            and len(out) > 0
            and names_follow(out[-1])
            and part not in VERB_WORDS
            and not names_follow(part)
        )
        out.append("{x}" if named else shape)
    return "/" if not out else "/" + "/".join(out)


def parse_rt_ms(b: bytes, start: int) -> Optional[int]:
    n = len(b)
    i = start
    whole = 0
    frac = 0
    scale = 100
    digits = 0
    while i < n and 48 <= b[i] <= 57:
        whole = whole * 10 + (b[i] - 48)
        digits += 1
        i += 1
    if i < n and b[i] == 46:
        i += 1
        while i < n and 48 <= b[i] <= 57:
            if scale > 0:
                frac += (b[i] - 48) * scale
                scale //= 10
            digits += 1
            i += 1
    if digits == 0:
        return None
    return whole * 1000 + frac


def parse_log_line(line: bytes) -> Optional[Tuple[str, int]]:
    if len(line) < 20:
        return None
    q1 = line.find(b'"')
    if q1 < 0:
        return None
    sp1 = line.find(b" ", q1 + 1)
    if sp1 < 0:
        return None
    sp2 = line.find(b" ", sp1 + 1)
    if sp2 < 0:
        return None
    q2 = line.find(b'"', sp2 + 1)
    if q2 < 0:
        return None
    st = q2 + 2
    if st + 3 > len(line):
        return None
    status = line[st:st + 3]
    if status == b"499" or status == b"101":
        return None
    rt_pos = line.find(b" rt=", q2)
    if rt_pos < 0:
        return None
    ms = parse_rt_ms(line, rt_pos + 4)
    if ms is None:
        return None
    raw_path = line[sp1 + 1:sp2]
    qm = raw_path.find(b"?")
    if qm >= 0:
        raw_path = raw_path[:qm]
    hm = raw_path.find(b"#")
    if hm >= 0:
        raw_path = raw_path[:hm]
    if not raw_path:
        return None
    low_path = raw_path.lower()
    if low_path.endswith(STATIC_EXTS):
        return None
    if any(s in raw_path for s in STREAM_NEEDLES):
        return None
    low_line = line.lower()
    if any(s in low_line for s in BOT_NEEDLES):
        return None
    return raw_path.decode("ascii"), ms


def _is_digit(c: int) -> bool:
    return 48 <= c <= 57


def _is_alpha(c: int) -> bool:
    return (65 <= c <= 90) or (97 <= c <= 122)


def _is_alnum(c: int) -> bool:
    return _is_digit(c) or _is_alpha(c)


def _is_space(c: int) -> bool:
    return c in (32, 9, 10, 13)


def scrub_sql(sql: bytes) -> str:
    n = len(sql)
    out = bytearray()
    i = 0
    while i < n:
        c = sql[i]
        if c == 39:  # '
            i += 1
            while i < n:
                bc = sql[i]
                if bc == 92:  # \
                    i += 2
                elif bc != 39:
                    i += 1
                elif i + 1 < n and sql[i + 1] == 39:
                    i += 2
                else:
                    i += 1
                    break
            out.append(63)  # ?
        elif c == 36:  # $
            j = i + 1
            while j < n and (_is_alnum(sql[j]) or sql[j] == 95):
                j += 1
            is_tag = j < n and sql[j] == 36 and (j == i + 1 or not _is_digit(sql[i + 1]))
            if not is_tag:
                out.extend(sql[i:j])
                i = j
            else:
                mark = sql[i:j + 1]
                pos = sql.find(mark, j + 1)
                out.append(63)
                i = n if pos < 0 else pos + len(mark)
        elif c == 34:  # "
            pos = sql.find(b'"', i + 1)
            end = n if pos < 0 else min(pos + 1, n)
            out.extend(sql[i:end])
            i = end
        elif c == 47 and i + 1 < n and sql[i + 1] == 42:  # /*
            pos = sql.find(b"*/", i + 2)
            i = n if pos < 0 else pos + 2
            if out and out[-1] != 32:
                out.append(32)
        elif c == 45 and i + 1 < n and sql[i + 1] == 45:  # --
            pos = sql.find(b"\n", i)
            i = n if pos < 0 else pos
            if out and out[-1] != 32:
                out.append(32)
        elif _is_space(c):
            if out and out[-1] != 32:
                out.append(32)
            i += 1
        elif _is_digit(c) and not (out and (_is_alnum(out[-1]) or out[-1] == 95 or out[-1] == 36)):
            while i < n and (_is_alnum(sql[i]) or sql[i] == 46):
                i += 1
            out.append(63)
        else:
            out.append(c)
            i += 1
    return out.decode("ascii").strip()


def query_identity(scrubbed: str) -> str:
    b = scrubbed.encode("ascii")
    n = len(b)
    if n > IDENTITY_CHARS:
        b = b[:IDENTITY_CHARS]
        n = IDENTITY_CHARS
    out = bytearray()
    i = 0
    while i < n:
        if b[i] == 36 and i + 1 < n and 48 <= b[i + 1] <= 57:
            i += 1
            while i < n and 48 <= b[i] <= 57:
                i += 1
            out.append(63)
        else:
            out.append(b[i])
            i += 1
    text = out.decode("ascii")
    for long_s, short_s in (("?, ?", "?"), ("?,?", "?"), ("(?), (?)", "(?)"), ("(?),(?)", "(?)")):
        while long_s in text:
            text = text.replace(long_s, short_s)
    return text


# ---------------------------------------------------------------------------
# Corpus generators
# ---------------------------------------------------------------------------

def generate_nginx(out_path: Path, truth_path: Path, num_lines: int, seed: int) -> None:
    rng = random.Random(seed)
    ips = [f"192.0.2.{i}" for i in range(1, 200)] + [f"198.51.100.{i}" for i in range(1, 200)] + [f"203.0.113.{i}" for i in range(1, 200)]
    normal_ua = [
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    ]
    bot_ua = [
        "Mozilla/5.0 (compatible; ExampleBot/1.0; +https://example.com/info)",
        "WebCrawler/2.1 (+https://example.org/info)",
        "curl/8.11.0",
        "python-requests/2.32.3",
        "Wget/1.24.5",
        "HeadlessChrome/131.0",
        "NetScanner/0.9",
        "FastSpider/3.0",
    ]
    users = [
        "mariorossi", "giuliabianchi", "lucaverdi", "annabruni", "paoloneri",
        "elenaferri", "marcoconti", "sararizzo", "fabioesposito", "chiararoma",
    ]
    stations = [
        "milano-centrale", "roma-termini", "torino-porta-nuova", "bologna-centrale",
        "firenze-santa-maria-novella", "venezia-santa-lucia", "napoli-centrale", "genova-piazza-principe",
    ]
    reset_tokens = [
        "abcdefghijkl1234", "deadbeefcafebabe", "qzkvtrwplmnbvcxz",
        "mnopqrstuvwx5678", "fedcba9876543210", "a1b2c3d4e5f6g7h8",
    ]
    static_paths = [
        "/assets/app.js", "/assets/style.css", "/images/logo.png", "/images/hero.webp",
        "/static/main.woff2", "/favicon.ico", "/assets/bundle.js.map", "/img/pic.avif",
        "/img/banner.jpg", "/img/icon.svg",
    ]
    stream_paths = [
        "/ws/live", "/api/v1/sse/events", "/stream/updates", "/it/ws/board",
    ]
    normal_paths = [
        "/",
        "/it/orario",
        "/en/trains/search",
        "/api/v1/health",
        "/api/v1/trains/status",
        "/api/v1/stations/list",
        "/api/v1/routes/popular",
        "/de/fahrplan/verbindungen",
        "/fr/horaires/recherche",
        "/users/settings",
        "/profile/me",
        "/api/v1/export.json",
        "/sitemap.xml",
        "/deep/a/b/c/d/e/f/g/h",
    ]

    # Build a precomputed pool of routes/lines templates for fast deterministic generation
    groups: Dict[str, List[int]] = defaultdict(list)
    route_cache: Dict[str, str] = {}
    kept = 0
    total_bytes = 0
    t0 = time.perf_counter()

    # Exact distribution across 1,000,000 lines:
    # 55% normal routes, 18% PII paths (users/reset/station/orders+query), 10% static assets,
    # 8% bots, 5% 499/101 statuses, 4% /ws /sse /stream
    with out_path.open("wb", buffering=4 * 1024 * 1024) as f:
        chunk: List[str] = []
        for idx in range(num_lines):
            r = rng.randrange(100)
            ip = ips[idx % len(ips)]
            sec = idx % 60
            minute = (idx // 60) % 60
            hour = (idx // 3600) % 24
            ts = f"26/Dec/2026:{hour:02d}:{minute:02d}:{sec:02d} +0000"
            ua = normal_ua[idx % len(normal_ua)]
            status = 200
            method = "GET"

            if r < 55:
                path = normal_paths[rng.randrange(len(normal_paths))]
                if path == "/api/v1/trains/status":
                    rt_ms = 20 + rng.randrange(480)
                elif path == "/api/v1/stations/list":
                    rt_ms = 40 + rng.randrange(1100)
                else:
                    rt_ms = 5 + rng.randrange(220)
                if r % 11 == 0:
                    path = f"{path}?page={rng.randrange(1, 20)}&lang=it"
            elif r < 73:
                kind = r - 55
                if kind < 5:
                    path = f"/users/{users[rng.randrange(len(users))]}"
                    rt_ms = 30 + rng.randrange(350)
                elif kind < 9:
                    path = f"/reset/{reset_tokens[rng.randrange(len(reset_tokens))]}"
                    rt_ms = 15 + rng.randrange(180)
                elif kind < 13:
                    path = f"/it/stazione/{stations[rng.randrange(len(stations))]}"
                    rt_ms = 50 + rng.randrange(900)
                elif kind < 16:
                    oid = 100000 + rng.randrange(900000)
                    path = f"/api/v1/orders/{oid}?token=secret{oid}"
                    rt_ms = 60 + rng.randrange(1400)
                else:
                    uid = 1000 + rng.randrange(99000)
                    path = f"/it/utenti/{uid}/profilo/{reset_tokens[uid % len(reset_tokens)]}"
                    rt_ms = 25 + rng.randrange(400)
            elif r < 83:
                path = static_paths[rng.randrange(len(static_paths))]
                rt_ms = 1 + rng.randrange(15)
            elif r < 91:
                path = normal_paths[rng.randrange(len(normal_paths))]
                ua = bot_ua[rng.randrange(len(bot_ua))]
                rt_ms = 10 + rng.randrange(150)
            elif r < 96:
                path = normal_paths[rng.randrange(len(normal_paths))]
                status = 499 if (r % 2 == 0) else 101
                rt_ms = 100 + rng.randrange(2000)
            else:
                path = stream_paths[rng.randrange(len(stream_paths))]
                rt_ms = 500 + rng.randrange(5000)

            rt_s = f"{rt_ms // 1000}.{rt_ms % 1000:03d}"
            line_str = f'{ip} - - [{ts}] "{method} {path} HTTP/1.1" {status} {120 + (idx % 4096)} "https://example.com/" "{ua}" rt={rt_s}\n'
            line_b = line_str.encode("ascii")
            chunk.append(line_str)
            total_bytes += len(line_b)

            parsed = parse_log_line(line_b[:-1])
            if parsed is not None:
                raw_path, ms = parsed
                kept += 1
                rt = route_cache.get(raw_path)
                if rt is None:
                    rt = route_of(raw_path)
                    route_cache[raw_path] = rt
                groups[rt].append(ms)

            if len(chunk) >= 8192:
                f.write("".join(chunk).encode("ascii"))
                chunk.clear()
        if chunk:
            f.write("".join(chunk).encode("ascii"))

    route_count = 0
    top_p95 = 0
    for arr in groups.values():
        if len(arr) < ROUTE_MIN:
            continue
        route_count += 1
        arr.sort()
        rank = (len(arr) * 95 + 99) // 100
        p95 = arr[rank - 1]
        if p95 > top_p95:
            top_p95 = p95

    truth = {
        "lines": num_lines,
        "bytes": total_bytes,
        "kept": kept,
        "routes": route_count,
        "top_p95_ms": top_p95,
        "seed": seed,
        "corpus_sha256": hashlib.sha256(out_path.read_bytes()).hexdigest()[:16],
    }
    truth_path.write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {out_path} ({num_lines:,} lines, {total_bytes / 1048576:.2f} MiB) in {time.perf_counter() - t0:.2f}s")
    print(f"  truth: kept={kept:,} routes={route_count} top_p95_ms={top_p95}")


def generate_sql(out_path: Path, truth_path: Path, num_queries: int, num_adv: int, seed: int) -> None:
    rng = random.Random(seed)
    tables = ["users", "orders", "items", "sessions", "events", "invoices", "stations", "routes", "tickets", "accounts"]
    cities = ["milano", "roma", "torino", "bologna", "firenze", "venezia", "napoli", "genova"]
    statuses = ["pending", "paid", "shipped", "cancelled", "active", "expired"]
    normal_count = num_queries - num_adv

    # Pre-build adversarial 8-16 KB string payloads (deterministic, ASCII, safe single-line)
    adv_payloads: List[str] = []
    for k in range(16):
        target_len = 8192 + k * 512  # 8 KB .. 15.5 KB
        if k % 4 == 0:
            # Repeated words with spaces and punctuation
            unit = f"alpha{k}_beta gamma/delta /*not_comment*/ --not_eol "
        elif k % 4 == 1:
            # Heavily escaped SQL doubled single quotes ''
            unit = "o''reilly''s data value ''quoted'' token "
        elif k % 4 == 2:
            # Backslash-escaped quotes \' (classic ReDoS stress)
            unit = r"item\'escaped\'payload\'seg "
        else:
            # Mixed parens, dollar signs, and commas inside literal
            unit = "($1, 'nested', a=1, b=2) /*x*/ $tag$ inner "
        reps = (target_len // len(unit)) + 1
        adv_payloads.append((unit * reps)[:target_len].rstrip("\\"))

    shapes: set[str] = set()
    fp_cache: Dict[str, str] = {}
    total_bytes = 0
    t0 = time.perf_counter()

    with out_path.open("wb", buffering=4 * 1024 * 1024) as f:
        chunk: List[str] = []
        # Deterministic interleaved positions for adversarial queries
        adv_step = max(1, num_queries // num_adv) if num_adv > 0 else num_queries + 1
        adv_emitted = 0

        for idx in range(num_queries):
            is_adv = (adv_emitted < num_adv) and (idx % adv_step == adv_step - 1 or (num_queries - idx) <= (num_adv - adv_emitted))
            t = tables[idx % len(tables)]
            t2 = tables[(idx + 3) % len(tables)]
            city = cities[idx % len(cities)]
            st = statuses[idx % len(statuses)]
            uid = 1000 + (idx * 37) % 900000
            price = f"{10 + (idx % 500)}.{idx % 100:02d}"

            if is_adv:
                payload = adv_payloads[adv_emitted % len(adv_payloads)]
                adv_emitted += 1
                if adv_emitted % 3 == 0:
                    q = f"UPDATE {t} SET blob_text = $adv${payload}$adv$, updated_at = {uid} WHERE id = {uid} AND status = '{st}'\n"
                else:
                    q = f"INSERT INTO {t} (user_id, payload, status, amount) VALUES ({uid}, '{payload}', '{st}', {price})\n"
            else:
                k = rng.randrange(10)
                if k < 2:
                    q = f"SELECT id, status, amount FROM {t} WHERE user_id = {uid} AND status = '{st}' AND city = '{city}' ORDER BY id DESC LIMIT 20\n"
                elif k < 4:
                    q = f"SELECT a.id, b.name, a.amount FROM {t} a JOIN {t2} b ON a.user_id = b.id WHERE b.email = 'user{uid}@example.org' AND a.amount > {price}\n"
                elif k < 5:
                    n_in = 3 + (idx % 12)
                    nums = ", ".join(str(uid + j) for j in range(n_in))
                    q = f"SELECT * FROM {t} WHERE id IN ({nums}) AND status = '{st}'\n"
                elif k < 6:
                    q = f"INSERT INTO {t} (user_id, email, amount, note) VALUES ({uid}, 'member{uid}@example.com', {price}, 'order ''{st}'' for {city}')\n"
                elif k < 7:
                    q = f"UPDATE {t} SET body = $body$hello {city} id={uid} /* literal */$body$, count = {uid % 99} WHERE id = $1 AND code = $2\n"
                elif k < 8:
                    q = f"/* trace_id={uid} user=synthetic */ SELECT \"id\", \"status\" FROM {t} WHERE created_ts >= {1700000000 + uid} /* end */ LIMIT 50\n"
                elif k < 9:
                    q = f"SELECT id, total FROM {t} WHERE ref = '{city}-{uid}' AND price = {price} -- req={uid} client=192.0.2.{uid % 250}\n"
                else:
                    q = f"SELECT id FROM {t} WHERE payload = $$raw-{city}-{uid}$$ AND parent_id = {uid // 3} AND flag = '{st}'\n"

            qb = q.encode("ascii")
            chunk.append(q)
            total_bytes += len(qb)

            scrubbed = scrub_sql(qb[:-1])
            ident = query_identity(scrubbed)
            fp = fp_cache.get(ident)
            if fp is None:
                key = f"bench/pg\nquery\n{ident}".encode("ascii")
                fp = blake3_hex12(key)
                fp_cache[ident] = fp
            shapes.add(fp)

            if len(chunk) >= 4096:
                f.write("".join(chunk).encode("ascii"))
                chunk.clear()
        if chunk:
            f.write("".join(chunk).encode("ascii"))

    assert adv_emitted == num_adv, f"expected {num_adv} adversarial queries, got {adv_emitted}"
    truth = {
        "queries": num_queries,
        "adversarial": adv_emitted,
        "bytes": total_bytes,
        "unique_shapes": len(shapes),
        "seed": seed,
        "corpus_sha256": hashlib.sha256(out_path.read_bytes()).hexdigest()[:16],
    }
    truth_path.write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {out_path} ({num_queries:,} queries incl. {adv_emitted:,} adversarial, {total_bytes / 1048576:.2f} MiB) in {time.perf_counter() - t0:.2f}s")
    print(f"  truth: unique_shapes={len(shapes)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate tardigrade benchmark corpora")
    parser.add_argument("--out-dir", default="/tmp/tardigrade-bench")
    parser.add_argument("--nginx-lines", type=int, default=1_000_000)
    parser.add_argument("--sql-queries", type=int, default=200_000)
    parser.add_argument("--sql-adv", type=int, default=2_000)
    parser.add_argument("--seed", type=int, default=20261226)
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    generate_nginx(out_dir / "nginx_1m.log", out_dir / "nginx_1m.truth.json", args.nginx_lines, args.seed)
    generate_sql(out_dir / "sql_200k.log", out_dir / "sql_200k.truth.json", args.sql_queries, args.sql_adv, args.seed + 1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
