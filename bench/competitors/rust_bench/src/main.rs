//! rust_bench — Rust 1.90 regex (DFA/PikeVM) competitor for tardigrade benchmarks.
//! Exact canonical parity with src/bench_mode.blood, routes.blood, scrub.blood, tables.blood.

use regex::bytes::Regex;
use std::collections::{HashMap, HashSet};
use std::env;
use std::fs;
use std::hint::black_box;
use std::process;
use std::time::Instant;

const ROUTE_MIN: usize = 5;
const MAX_SEGMENTS: usize = 6;
const IDENTITY_CHARS: usize = 700;
const TITLE_MAX: usize = 400;
const NAMES_MAX: usize = 160;

const B3_IV: [u32; 8] = [
    0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
    0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
];
const B3_PERM: [usize; 16] = [2, 6, 3, 10, 7, 0, 4, 13, 1, 11, 12, 5, 9, 14, 15, 8];

#[inline(always)]
fn b3_g(s: &mut [u32; 16], a: usize, b: usize, c: usize, d: usize, mx: u32, my: u32) {
    s[a] = s[a].wrapping_add(s[b]).wrapping_add(mx);
    s[d] = (s[d] ^ s[a]).rotate_right(16);
    s[c] = s[c].wrapping_add(s[d]);
    s[b] = (s[b] ^ s[c]).rotate_right(12);
    s[a] = s[a].wrapping_add(s[b]).wrapping_add(my);
    s[d] = (s[d] ^ s[a]).rotate_right(8);
    s[c] = s[c].wrapping_add(s[d]);
    s[b] = (s[b] ^ s[c]).rotate_right(7);
}

fn b3_compress(cv: [u32; 8], block: &[u8], blen: u32, counter: u64, flags: u32) -> [u32; 8] {
    let mut buf = [0u8; 64];
    buf[..block.len()].copy_from_slice(block);
    let mut m = [0u32; 16];
    for i in 0..16 {
        m[i] = u32::from_le_bytes([buf[i * 4], buf[i * 4 + 1], buf[i * 4 + 2], buf[i * 4 + 3]]);
    }
    let mut s = [
        cv[0], cv[1], cv[2], cv[3], cv[4], cv[5], cv[6], cv[7],
        B3_IV[0], B3_IV[1], B3_IV[2], B3_IV[3],
        counter as u32, (counter >> 32) as u32, blen, flags,
    ];
    for r in 0..7 {
        b3_g(&mut s, 0, 4, 8, 12, m[0], m[1]);
        b3_g(&mut s, 1, 5, 9, 13, m[2], m[3]);
        b3_g(&mut s, 2, 6, 10, 14, m[4], m[5]);
        b3_g(&mut s, 3, 7, 11, 15, m[6], m[7]);
        b3_g(&mut s, 0, 5, 10, 15, m[8], m[9]);
        b3_g(&mut s, 1, 6, 11, 12, m[10], m[11]);
        b3_g(&mut s, 2, 7, 8, 13, m[12], m[13]);
        b3_g(&mut s, 3, 4, 9, 14, m[14], m[15]);
        if r < 6 {
            let mut nm = [0u32; 16];
            for i in 0..16 {
                nm[i] = m[B3_PERM[i]];
            }
            m = nm;
        }
    }
    let mut out = [0u32; 8];
    for i in 0..8 {
        out[i] = s[i] ^ s[i + 8];
    }
    out
}

#[inline]
fn b3_parent(left: [u32; 8], right: [u32; 8], flags: u32) -> [u32; 8] {
    let mut blk = [0u8; 64];
    for i in 0..8 {
        blk[i * 4..i * 4 + 4].copy_from_slice(&left[i].to_le_bytes());
        blk[32 + i * 4..32 + i * 4 + 4].copy_from_slice(&right[i].to_le_bytes());
    }
    b3_compress(B3_IV, &blk, 64, 0, flags)
}

fn blake3_u64_prefix(data: &[u8]) -> [u8; 6] {
    let n = data.len();
    let out = if n <= 1024 {
        let mut cv = B3_IV;
        if n == 0 {
            b3_compress(cv, &[], 0, 0, 1 | 2 | 8)
        } else {
            let mut pos = 0;
            while pos < n {
                let end = (pos + 64).min(n);
                let mut fl = 0u32;
                if pos == 0 {
                    fl |= 1;
                }
                if end == n {
                    fl |= 2 | 8;
                }
                cv = b3_compress(cv, &data[pos..end], (end - pos) as u32, 0, fl);
                pos = end;
            }
            cv
        }
    } else {
        let mut stack: Vec<[u32; 8]> = Vec::new();
        let chunks = (n + 1023) / 1024;
        let mut res = B3_IV;
        for ci in 0..chunks {
            let cs = ci * 1024;
            let ce = (cs + 1024).min(n);
            let is_last = ci == chunks - 1;
            let mut cv = B3_IV;
            let mut pos = cs;
            while pos < ce {
                let end = (pos + 64).min(ce);
                let mut fl = 0u32;
                if pos == cs {
                    fl |= 1;
                }
                if end == ce {
                    fl |= 2;
                    if is_last && stack.is_empty() {
                        fl |= 8;
                    }
                }
                cv = b3_compress(cv, &data[pos..end], (end - pos) as u32, ci as u64, fl);
                pos = end;
            }
            if !is_last {
                let mut tc = (ci + 1) as u64;
                while (tc & 1) == 0 {
                    let left = stack.pop().unwrap();
                    cv = b3_parent(left, cv, 4);
                    tc >>= 1;
                }
                stack.push(cv);
            } else {
                while stack.len() > 1 {
                    let left = stack.pop().unwrap();
                    cv = b3_parent(left, cv, 4);
                }
                let left = stack.pop().unwrap();
                res = b3_parent(left, cv, 4 | 8);
            }
        }
        res
    };
    let mut b = [0u8; 8];
    b[0..4].copy_from_slice(&out[0].to_le_bytes());
    b[4..8].copy_from_slice(&out[1].to_le_bytes());
    [b[0], b[1], b[2], b[3], b[4], b[5]]
}

#[inline(always)]
fn is_digit(c: u8) -> bool {
    c.is_ascii_digit()
}

#[inline(always)]
fn is_alpha(c: u8) -> bool {
    c.is_ascii_alphabetic()
}

#[inline(always)]
fn is_alnum(c: u8) -> bool {
    c.is_ascii_alphanumeric()
}

#[inline(always)]
fn is_space(c: u8) -> bool {
    matches!(c, b' ' | b'\t' | b'\n' | b'\r')
}

fn is_name_word(w: &[u8]) -> bool {
    matches!(
        w,
        b"player" | b"players" | b"clan" | b"clans" | b"u" | b"member" | b"members" | b"team" | b"teams"
        | b"giocatore" | b"giocatori" | b"joueur" | b"joueurs" | b"spieler" | b"gracz" | b"speler"
        | b"station" | b"stations" | b"stazione" | b"stazioni" | b"gare" | b"gares" | b"bahnhof"
        | b"estacion" | b"stacja" | b"comune" | b"comuni" | b"commune" | b"city" | b"citta"
        | b"user" | b"users" | b"profile" | b"profiles" | b"account" | b"accounts" | b"utente" | b"utenti"
        | b"profilo" | b"profili" | b"benutzer" | b"nutzer" | b"profil" | b"konto" | b"utilisateur"
        | b"utilisateurs" | b"compte" | b"uzytkownik" | b"uzytkownicy" | b"gebruiker" | b"gebruikers"
        | b"profiel" | b"profielen"
        | b"reset" | b"token" | b"verify" | b"invite" | b"share" | b"password" | b"confirm" | b"activate"
        | b"unsubscribe" | b"reimposta" | b"verifica" | b"invito" | b"invita" | b"condividi"
        | b"zurucksetzen" | b"zuruecksetzen" | b"passwort" | b"verifizieren" | b"bestaetigen"
        | b"einladung" | b"einladen" | b"teilen" | b"reinitialiser" | b"reinitialisation" | b"verifier"
        | b"invitation" | b"inviter" | b"partager" | b"partage" | b"weryfikacja" | b"zaproszenie"
        | b"udostepnij" | b"herstellen" | b"wachtwoord" | b"verifieren" | b"uitnodiging" | b"uitnodigen"
        | b"delen"
    )
}

fn names_follow(w: &[u8]) -> bool {
    if is_name_word(w) {
        return true;
    }
    let mut start = 0;
    for i in 0..=w.len() {
        if i == w.len() || w[i] == b'-' || w[i] == b'_' {
            if is_name_word(&w[start..i]) {
                return true;
            }
            start = i + 1;
        }
    }
    false
}

fn is_verb(w: &[u8]) -> bool {
    matches!(
        w,
        b"search" | b"list" | b"top" | b"new" | b"all" | b"me" | b"stats" | b"history" | b"live"
        | b"settings" | b"login" | b"logout" | b"register" | b"edit" | b"delete" | b"request" | b"session"
    )
}

fn is_opaque(w: &[u8]) -> bool {
    if w.len() < 12 || w.contains(&b'-') || w.contains(&b'_') {
        return false;
    }
    let mut vowels = 0usize;
    let mut run = 0usize;
    let mut longest = 0usize;
    let mut hex = true;
    for &c in w {
        if !(b'a'..=b'f').contains(&c) {
            hex = false;
        }
        if matches!(c, b'a' | b'e' | b'i' | b'o' | b'u' | b'y') {
            vowels += 1;
            run = 0;
        } else {
            run += 1;
            if run > longest {
                longest = run;
            }
        }
    }
    hex || longest >= 6 || vowels * 4 < w.len()
}

fn segment_shape(p: &[u8]) -> &[u8] {
    if p.iter().all(|&c| is_digit(c)) {
        return b"{x}";
    }
    if p.len() == 2 && p[0] == b'v' && is_digit(p[1]) {
        return p;
    }
    if p.len() > 32 {
        return b"{x}";
    }
    let mut dots = 0usize;
    for &c in p {
        if c == b'.' {
            dots += 1;
        } else if !((b'a'..=b'z').contains(&c) || c == b'_' || c == b'-') {
            return b"{x}";
        }
    }
    if dots > 0
        && !(p.ends_with(b".json")
            || p.ends_with(b".xml")
            || p.ends_with(b".txt")
            || p.ends_with(b".php")
            || p.ends_with(b".html"))
    {
        return b"{x}";
    }
    let head = p.split(|&c| c == b'.').next().unwrap_or(p);
    if is_opaque(head) {
        return b"{x}";
    }
    p
}

fn route_of(path: &[u8], out: &mut Vec<u8>) {
    out.clear();
    let mut segs: [&[u8]; MAX_SEGMENTS + 1] = [&[]; MAX_SEGMENTS + 1];
    let mut n = 0usize;
    for part in path.split(|&c| c == b'/') {
        if part.is_empty() {
            continue;
        }
        if n == MAX_SEGMENTS {
            segs[n] = b"...";
            n += 1;
            break;
        }
        let sh = segment_shape(part);
        let named = sh == part
            && n > 0
            && names_follow(segs[n - 1])
            && !is_verb(part)
            && !names_follow(part);
        segs[n] = if named { b"{x}" } else { sh };
        n += 1;
    }
    if n == 0 {
        out.push(b'/');
        return;
    }
    for s in &segs[..n] {
        out.push(b'/');
        out.extend_from_slice(s);
    }
}

fn parse_rt_ms(b: &[u8]) -> Option<u64> {
    let mut i = 0usize;
    let mut whole = 0u64;
    let mut frac = 0u64;
    let mut scale = 100u64;
    let mut digits = 0usize;
    while i < b.len() && is_digit(b[i]) {
        whole = whole * 10 + (b[i] - b'0') as u64;
        digits += 1;
        i += 1;
    }
    if i < b.len() && b[i] == b'.' {
        i += 1;
        while i < b.len() && is_digit(b[i]) {
            if scale > 0 {
                frac += (b[i] - b'0') as u64 * scale;
                scale /= 10;
            }
            digits += 1;
            i += 1;
        }
    }
    if digits == 0 {
        None
    } else {
        Some(whole * 1000 + frac)
    }
}

fn bench_logs(path: &str) {
    let data = fs::read(path).unwrap_or_else(|e| {
        eprintln!("cannot read {}: {}", path, e);
        process::exit(1);
    });
    let log_re = Regex::new(r#""[^ ]+ ([^ ?#]+)(?:[?#][^ ]*)? [^"]*" (\d{3}).*? rt=([0-9]+(?:\.[0-9]*)?)"#).unwrap();
    let bot_re = Regex::new(r"(?i)bot|crawl|spider|curl|python|wget|headless|scanner").unwrap();
    let static_re = Regex::new(r"(?i)\.(?:js|css|png|jpg|svg|ico|woff2|map|webp|avif)$").unwrap();
    let stream_re = Regex::new(r"/ws|/sse|/stream").unwrap();

    let total_bytes = data.len();
    let t0 = Instant::now();
    let mut lines = 0u64;
    let mut kept = 0u64;
    let mut groups: HashMap<Vec<u8>, Vec<u64>> = HashMap::with_capacity(64);
    let mut route_buf = Vec::with_capacity(128);

    for line in data.split(|&b| b == b'\n') {
        if line.is_empty() {
            continue;
        }
        lines += 1;
        if line.len() < 20 {
            continue;
        }
        let Some(caps) = log_re.captures(line) else {
            continue;
        };
        let st = caps.get(2).unwrap().as_bytes();
        if st == b"499" || st == b"101" {
            continue;
        }
        let rp = caps.get(1).unwrap().as_bytes();
        if rp.is_empty() || static_re.is_match(rp) || stream_re.is_match(rp) || bot_re.is_match(line) {
            continue;
        }
        let Some(ms) = parse_rt_ms(caps.get(3).unwrap().as_bytes()) else {
            continue;
        };
        kept += 1;
        route_of(rp, &mut route_buf);
        if let Some(arr) = groups.get_mut(&route_buf) {
            arr.push(ms);
        } else {
            groups.insert(route_buf.clone(), vec![ms]);
        }
    }

    let mut route_count = 0u64;
    let mut top_p95 = 0u64;
    for arr in groups.values_mut() {
        if arr.len() < ROUTE_MIN {
            continue;
        }
        route_count += 1;
        arr.sort_unstable();
        let rank = (arr.len() * 95 + 99) / 100;
        let p95 = arr[rank - 1];
        if p95 > top_p95 {
            top_p95 = p95;
        }
    }
    let parse_ms = t0.elapsed().as_secs_f64() * 1000.0;
    println!(
        "{{\"engine\":\"rust1.90-regex\",\"lines\":{},\"bytes\":{},\"kept\":{},\"routes\":{},\"top_p95_ms\":{},\"parse_ms\":{:.3}}}",
        lines, total_bytes, kept, route_count, top_p95, parse_ms
    );
}

#[inline]
fn find_sub(hay: &[u8], needle: &[u8]) -> Option<usize> {
    if needle.is_empty() || needle.len() > hay.len() {
        return None;
    }
    let first = needle[0];
    let lim = hay.len() - needle.len() + 1;
    let mut i = 0;
    while i < lim {
        if hay[i] == first && &hay[i..i + needle.len()] == needle {
            return Some(i);
        }
        i += 1;
    }
    None
}

fn scrub_sql(sql: &[u8], out: &mut Vec<u8>) {
    out.clear();
    let n = sql.len();
    let mut i = 0usize;
    while i < n {
        let c = sql[i];
        if c == b'\'' {
            i += 1;
            while i < n {
                let bc = sql[i];
                if bc == b'\\' {
                    i += 2;
                } else if bc != b'\'' {
                    i += 1;
                } else if i + 1 < n && sql[i + 1] == b'\'' {
                    i += 2;
                } else {
                    i += 1;
                    break;
                }
            }
            out.push(b'?');
        } else if c == b'$' {
            let mut j = i + 1;
            while j < n && (is_alnum(sql[j]) || sql[j] == b'_') {
                j += 1;
            }
            let tag = j < n && sql[j] == b'$' && (j == i + 1 || !is_digit(sql[i + 1]));
            if !tag {
                out.extend_from_slice(&sql[i..j]);
                i = j;
            } else {
                let mark = &sql[i..j + 1];
                out.push(b'?');
                if let Some(pos) = find_sub(&sql[j + 1..], mark) {
                    i = (j + 1 + pos + mark.len()).min(n);
                } else {
                    i = n;
                }
            }
        } else if c == b'"' {
            let end = match sql[i + 1..].iter().position(|&b| b == b'"') {
                Some(p) => i + 1 + p + 1,
                None => n,
            };
            out.extend_from_slice(&sql[i..end]);
            i = end;
        } else if c == b'/' && i + 1 < n && sql[i + 1] == b'*' {
            i = match find_sub(&sql[i + 2..], b"*/") {
                Some(p) => i + 2 + p + 2,
                None => n,
            };
            if let Some(&last) = out.last() {
                if last != b' ' {
                    out.push(b' ');
                }
            }
        } else if c == b'-' && i + 1 < n && sql[i + 1] == b'-' {
            i = match sql[i..].iter().position(|&b| b == b'\n') {
                Some(p) => i + p,
                None => n,
            };
            if let Some(&last) = out.last() {
                if last != b' ' {
                    out.push(b' ');
                }
            }
        } else if is_space(c) {
            if let Some(&last) = out.last() {
                if last != b' ' {
                    out.push(b' ');
                }
            }
            i += 1;
        } else if is_digit(c)
            && !out
                .last()
                .map(|&l| is_alnum(l) || l == b'_' || l == b'$')
                .unwrap_or(false)
        {
            while i < n && (is_alnum(sql[i]) || sql[i] == b'.') {
                i += 1;
            }
            out.push(b'?');
        } else {
            out.push(c);
            i += 1;
        }
    }
    while out.last().map(|&b| is_space(b)).unwrap_or(false) {
        out.pop();
    }
}

fn first_chars_bytes(b: &[u8], max: usize) -> &[u8] {
    let mut seen = 0usize;
    for (i, &c) in b.iter().enumerate() {
        if c & 0xC0 == 0x80 {
            continue;
        }
        if seen == max {
            return &b[..i];
        }
        seen += 1;
    }
    b
}

fn replace_all_bytes(src: &[u8], from: &[u8], to: &[u8], dst: &mut Vec<u8>) -> bool {
    let mut changed = false;
    dst.clear();
    let mut i = 0;
    while i < src.len() {
        if i + from.len() <= src.len() && &src[i..i + from.len()] == from {
            dst.extend_from_slice(to);
            i += from.len();
            changed = true;
        } else {
            dst.push(src[i]);
            i += 1;
        }
    }
    changed
}

fn query_identity(scrubbed: &[u8], a: &mut Vec<u8>, b: &mut Vec<u8>) {
    let head = first_chars_bytes(scrubbed, IDENTITY_CHARS);
    a.clear();
    let mut i = 0;
    while i < head.len() {
        if head[i] == b'$' && i + 1 < head.len() && is_digit(head[i + 1]) {
            i += 1;
            while i < head.len() && is_digit(head[i]) {
                i += 1;
            }
            a.push(b'?');
        } else {
            a.push(head[i]);
            i += 1;
        }
    }
    let rules: [(&[u8], &[u8]); 4] = [
        (b"?, ?", b"?"),
        (b"?,?", b"?"),
        (b"(?), (?)", b"(?)"),
        (b"(?),(?)", b"(?)"),
    ];
    for (from, to) in rules {
        while replace_all_bytes(a, from, to, b) {
            std::mem::swap(a, b);
        }
    }
}

fn eq_ignore_ascii(a: &[u8], b: &[u8]) -> bool {
    a.eq_ignore_ascii_case(b)
}

fn query_title_len(sql: &[u8]) -> usize {
    if sql.len() <= TITLE_MAX {
        return sql.len();
    }
    let mut words: Vec<Vec<u8>> = Vec::with_capacity(32);
    let mut cur: Vec<u8> = Vec::with_capacity(24);
    let mut quoted = false;
    for &c in sql {
        if c == b'"' {
            quoted = !quoted;
        }
        if quoted || c == b'"' || is_alnum(c) || c == b'_' || c == b'.' || c == b'$' || c >= 128 {
            cur.push(c);
            continue;
        }
        if !cur.is_empty() {
            words.push(std::mem::take(&mut cur));
        }
        if matches!(c, b'(' | b')' | b',') {
            words.push(vec![c]);
        }
    }
    if !cur.is_empty() {
        words.push(cur);
    }
    let mut own: HashSet<Vec<u8>> = HashSet::new();
    for i in 1..words.len() {
        if !eq_ignore_ascii(&words[i], b"as") {
            continue;
        }
        let mut at = i + 1;
        while at < words.len()
            && (eq_ignore_ascii(&words[at], b"not") || eq_ignore_ascii(&words[at], b"materialized"))
        {
            at += 1;
        }
        if at >= words.len() || words[at] != b"(" {
            continue;
        }
        let mut nm = i - 1;
        if words[nm] == b")" {
            while nm > 0 && words[nm] != b"(" {
                nm -= 1;
            }
            if nm > 0 {
                nm -= 1;
            }
        }
        own.insert(words[nm].to_ascii_lowercase());
    }
    let mut opened: Vec<Vec<u8>> = Vec::new();
    let mut named: HashSet<&[u8]> = HashSet::new();
    let mut reads_len = 0usize;
    for i in 0..words.len() {
        let w = words[i].to_ascii_lowercase();
        let before = if i > 0 {
            words[i - 1].to_ascii_lowercase()
        } else {
            Vec::new()
        };
        if w == b"(" {
            opened.push(before);
        } else if w == b")" {
            opened.pop();
        } else if w == b"from" || w == b"join" || w == b"into" || w == b"update" {
            let takes_from = opened.last().map(|s| {
                matches!(s.as_slice(), b"extract" | b"substring" | b"trim" | b"overlay")
            }).unwrap_or(false);
            if w == b"from" && (before == b"distinct" || takes_from) {
                continue;
            }
            let mut at = i + 1;
            if at < words.len()
                && (eq_ignore_ascii(&words[at], b"only") || eq_ignore_ascii(&words[at], b"lateral"))
            {
                at += 1;
            }
            if at >= words.len() {
                continue;
            }
            let nm = words[at].as_slice();
            let low = nm.to_ascii_lowercase();
            let called = w != b"into" && at + 1 < words.len() && words[at + 1] == b"(";
            let is_nm = !nm.is_empty() && (is_alpha(nm[0]) || nm[0] == b'_' || nm[0] == b'"' || nm[0] >= 128);
            let reserved = matches!(
                low.as_slice(),
                b"select" | b"set" | b"of" | b"skip" | b"nowait" | b"unnest" | b"values" | b"where" | b"the"
            );
            if called || !is_nm || reserved || own.contains(&low) || named.contains(nm) {
                continue;
            }
            let one_len = w.len() + 1 + nm.len();
            if reads_len + one_len > NAMES_MAX {
                break;
            }
            reads_len += 1 + one_len;
            named.insert(nm);
        }
    }
    if reads_len == 0 {
        return TITLE_MAX;
    }
    let lim = (TITLE_MAX.saturating_sub(reads_len + 6)).min(sql.len());
    let mut end = lim;
    while end > 0 && end < sql.len() && sql[end] != b' ' {
        end -= 1;
    }
    end + 6 + reads_len
}

fn bench_sql(path: &str) {
    let data = fs::read(path).unwrap_or_else(|e| {
        eprintln!("cannot read {}: {}", path, e);
        process::exit(1);
    });
    let total_bytes = data.len();
    let t0 = Instant::now();
    let mut queries = 0u64;
    let mut shapes: HashSet<[u8; 6]> = HashSet::with_capacity(256);
    let mut scrubbed = Vec::with_capacity(1024);
    let mut id_a = Vec::with_capacity(800);
    let mut id_b = Vec::with_capacity(800);
    let mut key_buf = Vec::with_capacity(800);
    let mut title_sink = 0usize;

    for line in data.split(|&b| b == b'\n') {
        if line.is_empty() {
            continue;
        }
        queries += 1;
        scrub_sql(line, &mut scrubbed);
        query_identity(&scrubbed, &mut id_a, &mut id_b);
        title_sink = title_sink.wrapping_add(query_title_len(&scrubbed));
        key_buf.clear();
        key_buf.extend_from_slice(b"bench/pg\nquery\n");
        key_buf.extend_from_slice(&id_a);
        let fp = blake3_u64_prefix(&key_buf);
        shapes.insert(fp);
    }
    black_box(title_sink);
    let parse_ms = t0.elapsed().as_secs_f64() * 1000.0;
    println!(
        "{{\"engine\":\"rust1.90-regex\",\"queries\":{},\"bytes\":{},\"unique_shapes\":{},\"parse_ms\":{:.3}}}",
        queries, total_bytes, shapes.len(), parse_ms
    );
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() != 3 || (args[1] != "--logs" && args[1] != "--sql") {
        eprintln!("usage: rust_bench --logs|--sql <file>");
        process::exit(2);
    }
    if args[1] == "--logs" {
        bench_logs(&args[2]);
    } else {
        bench_sql(&args[2]);
    }
}
