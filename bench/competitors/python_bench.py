#!/usr/bin/env python3
"""Python 3.14 regex competitor for tardigrade benchmarks (--logs / --sql).

Models Python-based log/SQL parsers using stdlib `re` (CPython backtracking NFA).
Implements exact canonical parity with src/bench_mode.blood, src/routes.blood,
src/scrub.blood, src/tables.blood, and src/bytes.blood (no cross-line caching).
"""

from __future__ import annotations

import json
import re
import struct
import sys
import time
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

ROUTE_MIN = 5
MAX_SEGMENTS = 6
IDENTITY_CHARS = 700
TITLE_MAX = 400
NAMES_MAX = 160

# Regexes matching canonical rules
LOG_LINE_RE = re.compile(r'"[^ ]+ ([^ ?#]+)(?:[?#][^ ]*)? [^"]*" (\d{3}).*? rt=([0-9]+(?:\.[0-9]*)?)')
BOT_RE = re.compile(r"bot|crawl|spider|curl|python|wget|headless|scanner", re.IGNORECASE)
STATIC_RE = re.compile(r"\.(?:js|css|png|jpg|svg|ico|woff2|map|webp|avif)$", re.IGNORECASE)
STREAM_RE = re.compile(r"/ws|/sse|/stream")
DOLLAR_PARAM_RE = re.compile(r"\$[0-9]+")

# Single-pass ordered SQL tokenizer regex matching scrub_sql exactly
SQL_TOKEN_RE = re.compile(
    r"'(?:[^'\\]+|\\.|'')*'?"              # single-quoted string
    r"|\$([A-Za-z0-9_]*)\$"                # dollar tag candidate (handled specially)
    r'|"[^"]*"?'                           # double-quoted identifier
    r"|/\*(?:[^*]+|\*(?!/))*(?:\*/|$)"     # block comment
    r"|--[^\n]*"                           # line comment
    r"|[ \t\n\r]+"                         # whitespace
    r"|[0-9][A-Za-z0-9_.]*"                # numeric literal candidate
)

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
ALLOW_EXTS = (".json", ".xml", ".txt", ".php", ".html")
RESERVED_SQL = frozenset({"select", "set", "of", "skip", "nowait", "unnest", "values", "where", "the"})
TAKES_FROM = frozenset({"extract", "substring", "trim", "overlay"})

# BLAKE3 constants
_B3_IV = (
    0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
    0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
)
_B3_CHUNK_START = 1
_B3_CHUNK_END = 2
_B3_PARENT = 4
_B3_ROOT = 8
_M32 = 0xFFFFFFFF


def _b3_compress(cv: Tuple[int, ...], block: bytes, block_len: int, counter: int, flags: int) -> Tuple[int, ...]:
    if len(block) < 64:
        block = block + b"\x00" * (64 - len(block))
    m0, m1, m2, m3, m4, m5, m6, m7, m8, m9, m10, m11, m12, m13, m14, m15 = struct.unpack("<16I", block)
    s0, s1, s2, s3, s4, s5, s6, s7 = cv
    s8, s9, s10, s11 = 0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A
    s12, s13, s14, s15 = counter & _M32, (counter >> 32) & _M32, block_len, flags
    M = _M32
    for r in range(7):
        # col 0
        s0 = (s0 + s4 + m0) & M; s12 ^= s0; s12 = ((s12 >> 16) | (s12 << 16)) & M
        s8 = (s8 + s12) & M; s4 ^= s8; s4 = ((s4 >> 12) | (s4 << 20)) & M
        s0 = (s0 + s4 + m1) & M; s12 ^= s0; s12 = ((s12 >> 8) | (s12 << 24)) & M
        s8 = (s8 + s12) & M; s4 ^= s8; s4 = ((s4 >> 7) | (s4 << 25)) & M
        # col 1
        s1 = (s1 + s5 + m2) & M; s13 ^= s1; s13 = ((s13 >> 16) | (s13 << 16)) & M
        s9 = (s9 + s13) & M; s5 ^= s9; s5 = ((s5 >> 12) | (s5 << 20)) & M
        s1 = (s1 + s5 + m3) & M; s13 ^= s1; s13 = ((s13 >> 8) | (s13 << 24)) & M
        s9 = (s9 + s13) & M; s5 ^= s9; s5 = ((s5 >> 7) | (s5 << 25)) & M
        # col 2
        s2 = (s2 + s6 + m4) & M; s14 ^= s2; s14 = ((s14 >> 16) | (s14 << 16)) & M
        s10 = (s10 + s14) & M; s6 ^= s10; s6 = ((s6 >> 12) | (s6 << 20)) & M
        s2 = (s2 + s6 + m5) & M; s14 ^= s2; s14 = ((s14 >> 8) | (s14 << 24)) & M
        s10 = (s10 + s14) & M; s6 ^= s10; s6 = ((s6 >> 7) | (s6 << 25)) & M
        # col 3
        s3 = (s3 + s7 + m6) & M; s15 ^= s3; s15 = ((s15 >> 16) | (s15 << 16)) & M
        s11 = (s11 + s15) & M; s7 ^= s11; s7 = ((s7 >> 12) | (s7 << 20)) & M
        s3 = (s3 + s7 + m7) & M; s15 ^= s3; s15 = ((s15 >> 8) | (s15 << 24)) & M
        s11 = (s11 + s15) & M; s7 ^= s11; s7 = ((s7 >> 7) | (s7 << 25)) & M
        # diag 0
        s0 = (s0 + s5 + m8) & M; s15 ^= s0; s15 = ((s15 >> 16) | (s15 << 16)) & M
        s10 = (s10 + s15) & M; s5 ^= s10; s5 = ((s5 >> 12) | (s5 << 20)) & M
        s0 = (s0 + s5 + m9) & M; s15 ^= s0; s15 = ((s15 >> 8) | (s15 << 24)) & M
        s10 = (s10 + s15) & M; s5 ^= s10; s5 = ((s5 >> 7) | (s5 << 25)) & M
        # diag 1
        s1 = (s1 + s6 + m10) & M; s12 ^= s1; s12 = ((s12 >> 16) | (s12 << 16)) & M
        s11 = (s11 + s12) & M; s6 ^= s11; s6 = ((s6 >> 12) | (s6 << 20)) & M
        s1 = (s1 + s6 + m11) & M; s12 ^= s1; s12 = ((s12 >> 8) | (s12 << 24)) & M
        s11 = (s11 + s12) & M; s6 ^= s11; s6 = ((s6 >> 7) | (s6 << 25)) & M
        # diag 2
        s2 = (s2 + s7 + m12) & M; s13 ^= s2; s13 = ((s13 >> 16) | (s13 << 16)) & M
        s8 = (s8 + s13) & M; s7 ^= s8; s7 = ((s7 >> 12) | (s7 << 20)) & M
        s2 = (s2 + s7 + m13) & M; s13 ^= s2; s13 = ((s13 >> 8) | (s13 << 24)) & M
        s8 = (s8 + s13) & M; s7 ^= s8; s7 = ((s7 >> 7) | (s7 << 25)) & M
        # diag 3
        s3 = (s3 + s4 + m14) & M; s14 ^= s3; s14 = ((s14 >> 16) | (s14 << 16)) & M
        s9 = (s9 + s14) & M; s4 ^= s9; s4 = ((s4 >> 12) | (s4 << 20)) & M
        s3 = (s3 + s4 + m15) & M; s14 ^= s3; s14 = ((s14 >> 8) | (s14 << 24)) & M
        s9 = (s9 + s14) & M; s4 ^= s9; s4 = ((s4 >> 7) | (s4 << 25)) & M
        if r < 6:
            m0, m1, m2, m3, m4, m5, m6, m7, m8, m9, m10, m11, m12, m13, m14, m15 = (
                m2, m6, m3, m10, m7, m0, m4, m13, m1, m11, m12, m5, m9, m14, m15, m8
            )
    return (
        s0 ^ s8, s1 ^ s9, s2 ^ s10, s3 ^ s11,
        s4 ^ s12, s5 ^ s13, s6 ^ s14, s7 ^ s15,
    )


def blake3_hex12(data: bytes) -> str:
    n = len(data)
    if n <= 1024:
        cv = _B3_IV
        if n == 0:
            cv = _b3_compress(cv, b"", 0, 0, _B3_CHUNK_START | _B3_CHUNK_END | _B3_ROOT)
            return struct.pack("<2I", cv[0], cv[1])[:6].hex()
        pos = 0
        while pos < n:
            blk = data[pos:pos + 64]
            flags = (_B3_CHUNK_START if pos == 0 else 0) | (_B3_CHUNK_END | _B3_ROOT if pos + 64 >= n else 0)
            cv = _b3_compress(cv, blk, len(blk), 0, flags)
            pos += 64
        return struct.pack("<2I", cv[0], cv[1])[:6].hex()
    cv_stack: List[Tuple[int, ...]] = []
    chunks = (n + 1023) // 1024
    for c_idx in range(chunks):
        chunk = data[c_idx * 1024:(c_idx + 1) * 1024]
        is_last = c_idx == chunks - 1
        cv = _B3_IV
        pos = 0
        while pos < len(chunk):
            blk = chunk[pos:pos + 64]
            flags = (_B3_CHUNK_START if pos == 0 else 0)
            if pos + 64 >= len(chunk):
                flags |= _B3_CHUNK_END
                if is_last and not cv_stack:
                    flags |= _B3_ROOT
            cv = _b3_compress(cv, blk, len(blk), c_idx, flags)
            pos += 64
        if not is_last:
            tc = c_idx + 1
            while (tc & 1) == 0:
                left = cv_stack.pop()
                cv = _b3_compress(_B3_IV, struct.pack("<8I8I", *(left + cv)), 64, 0, _B3_PARENT)
                tc >>= 1
            cv_stack.append(cv)
        else:
            while len(cv_stack) > 1:
                left = cv_stack.pop()
                cv = _b3_compress(_B3_IV, struct.pack("<8I8I", *(left + cv)), 64, 0, _B3_PARENT)
            left = cv_stack.pop()
            cv = _b3_compress(_B3_IV, struct.pack("<8I8I", *(left + cv)), 64, 0, _B3_PARENT | _B3_ROOT)
            return struct.pack("<2I", cv[0], cv[1])[:6].hex()
    raise RuntimeError("unreachable")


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
    out: List[str] = []
    for part in path.split("/"):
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


def parse_rt_ms(rt_str: str) -> Optional[int]:
    if not rt_str:
        return None
    if "." in rt_str:
        whole_s, frac_s = rt_str.split(".", 1)
        whole = int(whole_s) if whole_s else 0
        frac_s = (frac_s + "000")[:3]
        frac = int(frac_s)
        return whole * 1000 + frac
    return int(rt_str) * 1000


def bench_logs(path: str) -> dict:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    total_bytes = len(content.encode("utf-8"))
    t0 = time.perf_counter_ns()
    lines = 0
    kept = 0
    groups: Dict[str, List[int]] = defaultdict(list)

    for line in content.split("\n"):
        if not line:
            continue
        lines += 1
        if len(line) < 20:
            continue
        m = LOG_LINE_RE.search(line)
        if m is None:
            continue
        status = m.group(2)
        if status == "499" or status == "101":
            continue
        raw_path = m.group(1)
        if not raw_path or STATIC_RE.search(raw_path) or STREAM_RE.search(raw_path):
            continue
        if BOT_RE.search(line):
            continue
        ms = parse_rt_ms(m.group(3))
        if ms is None:
            continue
        kept += 1
        groups[route_of(raw_path)].append(ms)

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

    parse_ms = (time.perf_counter_ns() - t0) / 1e6
    return {
        "engine": "python3.14-re",
        "lines": lines,
        "bytes": total_bytes,
        "kept": kept,
        "routes": route_count,
        "top_p95_ms": top_p95,
        "parse_ms": round(parse_ms, 3),
    }


def _inside_word(last_char: str) -> bool:
    return ("0" <= last_char <= "9") or ("a" <= last_char <= "z") or ("A" <= last_char <= "Z") or last_char in ("_", "$")


def scrub_sql_re(sql: str) -> str:
    n = len(sql)
    out: List[str] = []
    pos = 0
    search = SQL_TOKEN_RE.search
    while pos < n:
        m = search(sql, pos)
        if m is None:
            out.append(sql[pos:])
            break
        s, e = m.span()
        if s > pos:
            out.append(sql[pos:s])
        tok = m.group(0)
        c0 = tok[0]
        if c0 == "'":
            out.append("?")
            pos = e
        elif c0 == "$":
            tag_inner = m.group(1)
            if tag_inner and ("0" <= tag_inner[0] <= "9"):
                out.append(tok[:-1])
                pos = e - 1
            else:
                end_pos = sql.find(tok, e)
                out.append("?")
                pos = n if end_pos < 0 else end_pos + len(tok)
        elif c0 == '"':
            out.append(tok)
            pos = e
        elif c0 == "/" or c0 == "-" or c0 in " \t\n\r":
            if out and not out[-1].endswith(" "):
                out.append(" ")
            pos = e
        else:
            # digit literal candidate
            if out and _inside_word(out[-1][-1]):
                out.append(tok)
            else:
                out.append("?")
            pos = e
    return "".join(out).strip()


def query_identity(scrubbed: str) -> str:
    text = scrubbed[:IDENTITY_CHARS]
    text = DOLLAR_PARAM_RE.sub("?", text)
    for long_s, short_s in (("?, ?", "?"), ("?,?", "?"), ("(?), (?)", "(?)"), ("(?),(?)", "(?)")):
        while long_s in text:
            text = text.replace(long_s, short_s)
    return text


def words_of(sql: str) -> List[str]:
    out: List[str] = []
    cur: List[str] = []
    quoted = False
    for c in sql:
        if c == '"':
            quoted = not quoted
        o = ord(c)
        if quoted or c == '"' or c.isascii() and c.isalnum() or c in "_.$" or o >= 128:
            cur.append(c)
            continue
        if cur:
            out.append("".join(cur))
            cur.clear()
        if c in "(),":
            out.append(c)
    if cur:
        out.append("".join(cur))
    return out


def own_names(words: List[str]) -> set[str]:
    out: set[str] = set()
    nw = len(words)
    for i in range(1, nw):
        if words[i].lower() != "as":
            continue
        at = i + 1
        while at < nw and words[at].lower() in ("not", "materialized"):
            at += 1
        if at >= nw or words[at] != "(":
            continue
        name = i - 1
        if words[name] == ")":
            while name > 0 and words[name] != "(":
                name -= 1
            if name > 0:
                name -= 1
        out.add(words[name].lower())
    return out


def query_title(sql: str) -> str:
    if len(sql) <= TITLE_MAX:
        return sql
    words = words_of(sql)
    own = own_names(words)
    opened: List[str] = []
    named: set[str] = set()
    reads_list: List[str] = []
    nw = len(words)
    for i, raw in enumerate(words):
        w = raw.lower()
        before = words[i - 1].lower() if i > 0 else ""
        if w == "(":
            opened.append(before)
        elif w == ")":
            if opened:
                opened.pop()
        elif w in ("from", "join", "into", "update"):
            if w == "from" and (before == "distinct" or (opened and opened[-1] in TAKES_FROM)):
                continue
            at = i + 1
            if at < nw and words[at].lower() in ("only", "lateral"):
                at += 1
            if at >= nw:
                continue
            name = words[at]
            low = name.lower()
            called = w != "into" and at + 1 < nw and words[at + 1] == "("
            c0 = name[0]
            is_nm = ("a" <= c0 <= "z") or ("A" <= c0 <= "Z") or c0 in '_"' or ord(c0) >= 128
            if called or not is_nm or low in RESERVED_SQL or low in own or name in named:
                continue
            reads_list.append(f"{w.upper()} {name}")
            named.add(name)
    reads = ""
    for one in reads_list:
        if len(reads) + len(one) > NAMES_MAX:
            break
        reads += " " + one
    if not reads:
        return sql[:TITLE_MAX - 3] + "..."
    limit = min(TITLE_MAX - len(reads) - 6, len(sql))
    end = limit
    while end > 0 and end < len(sql) and sql[end] != " ":
        end -= 1
    return f"{sql[:end].strip()} (...){reads}"


def bench_sql(path: str) -> dict:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    total_bytes = len(content.encode("utf-8"))
    t0 = time.perf_counter_ns()
    queries = 0
    shapes: set[str] = set()
    title_sink = 0
    for line in content.split("\n"):
        if not line:
            continue
        queries += 1
        scrubbed = scrub_sql_re(line)
        ident = query_identity(scrubbed)
        title_sink += len(query_title(scrubbed))
        fp = blake3_hex12(f"bench/pg\nquery\n{ident}".encode("utf-8"))
        shapes.add(fp)
    parse_ms = (time.perf_counter_ns() - t0) / 1e6
    _ = title_sink
    return {
        "engine": "python3.14-re",
        "queries": queries,
        "bytes": total_bytes,
        "unique_shapes": len(shapes),
        "parse_ms": round(parse_ms, 3),
    }


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("--logs", "--sql"):
        print("usage: python_bench.py --logs|--sql <file>", file=sys.stderr)
        return 2
    res = bench_logs(sys.argv[2]) if sys.argv[1] == "--logs" else bench_sql(sys.argv[2])
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
