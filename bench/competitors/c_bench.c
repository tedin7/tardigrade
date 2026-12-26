/* c_bench.c — Hard C baseline (gcc -O3 -march=native) for tardigrade benchmarks.
 * Hand-tuned byte scanner + open-addressing hash tables + BLAKE3.
 * Exact canonical parity with src/bench_mode.blood, routes.blood, scrub.blood, tables.blood.
 * Compile: gcc -O3 -march=native -o /tmp/tardigrade-bench/c_bench bench/competitors/c_bench.c
 */
#define _GNU_SOURCE
#include <ctype.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define ROUTE_MIN 5
#define MAX_SEGMENTS 6
#define IDENTITY_CHARS 700
#define TITLE_MAX 400
#define NAMES_MAX 160

static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1e6;
}

static uint8_t *read_all(const char *path, size_t *out_len) {
    FILE *f = fopen(path, "rb");
    if (!f) { perror(path); exit(1); }
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    if (sz < 0) { perror("ftell"); exit(1); }
    fseek(f, 0, SEEK_SET);
    uint8_t *buf = (uint8_t *)malloc((size_t)sz + 1);
    if (!buf) { fprintf(stderr, "oom\n"); exit(1); }
    size_t got = fread(buf, 1, (size_t)sz, f);
    fclose(f);
    if (got != (size_t)sz) { fprintf(stderr, "short read\n"); exit(1); }
    buf[sz] = 0;
    *out_len = (size_t)sz;
    return buf;
}

/* ---------------- BLAKE3 (standard, single & multi-chunk) ---------------- */
static const uint32_t B3_IV[8] = {
    0x6A09E667u, 0xBB67AE85u, 0x3C6EF372u, 0xA54FF53Au,
    0x510E527Fu, 0x9B05688Cu, 0x1F83D9ABu, 0x5BE0CD19u,
};
static const uint8_t B3_PERM[16] = {2, 6, 3, 10, 7, 0, 4, 13, 1, 11, 12, 5, 9, 14, 15, 8};

static inline uint32_t rotr32(uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }

static inline void b3_g(uint32_t s[16], int a, int b, int c, int d, uint32_t mx, uint32_t my) {
    s[a] = s[a] + s[b] + mx;
    s[d] = rotr32(s[d] ^ s[a], 16);
    s[c] = s[c] + s[d];
    s[b] = rotr32(s[b] ^ s[c], 12);
    s[a] = s[a] + s[b] + my;
    s[d] = rotr32(s[d] ^ s[a], 8);
    s[c] = s[c] + s[d];
    s[b] = rotr32(s[b] ^ s[c], 7);
}

static void b3_compress(const uint32_t cv[8], const uint8_t *block, size_t blen, uint64_t ctr, uint32_t flags, uint32_t out[8]) {
    uint8_t buf[64];
    memset(buf, 0, 64);
    if (blen > 0) memcpy(buf, block, blen);
    uint32_t m[16];
    memcpy(m, buf, 64);
    uint32_t s[16] = {
        cv[0], cv[1], cv[2], cv[3], cv[4], cv[5], cv[6], cv[7],
        B3_IV[0], B3_IV[1], B3_IV[2], B3_IV[3],
        (uint32_t)ctr, (uint32_t)(ctr >> 32), (uint32_t)blen, flags
    };
    for (int r = 0; r < 7; r++) {
        b3_g(s, 0, 4, 8, 12, m[0], m[1]);
        b3_g(s, 1, 5, 9, 13, m[2], m[3]);
        b3_g(s, 2, 6, 10, 14, m[4], m[5]);
        b3_g(s, 3, 7, 11, 15, m[6], m[7]);
        b3_g(s, 0, 5, 10, 15, m[8], m[9]);
        b3_g(s, 1, 6, 11, 12, m[10], m[11]);
        b3_g(s, 2, 7, 8, 13, m[12], m[13]);
        b3_g(s, 3, 4, 9, 14, m[14], m[15]);
        if (r < 6) {
            uint32_t nm[16];
            for (int i = 0; i < 16; i++) nm[i] = m[B3_PERM[i]];
            memcpy(m, nm, 64);
        }
    }
    for (int i = 0; i < 8; i++) out[i] = s[i] ^ s[i + 8];
}

static uint64_t blake3_fp48(const uint8_t *data, size_t n) {
    uint32_t res[8];
    if (n <= 1024) {
        uint32_t cv[8];
        memcpy(cv, B3_IV, sizeof(cv));
        if (n == 0) {
            b3_compress(cv, data, 0, 0, 1 | 2 | 8, res);
        } else {
            for (size_t pos = 0; pos < n; pos += 64) {
                size_t end = pos + 64 < n ? pos + 64 : n;
                uint32_t fl = (pos == 0 ? 1u : 0u) | (end == n ? (2u | 8u) : 0u);
                uint32_t next[8];
                b3_compress(cv, data + pos, end - pos, 0, fl, next);
                memcpy(cv, next, sizeof(cv));
            }
            memcpy(res, cv, sizeof(cv));
        }
    } else {
        uint32_t stack[64][8];
        size_t sp = 0;
        size_t chunks = (n + 1023) / 1024;
        for (size_t ci = 0; ci < chunks; ci++) {
            size_t cs = ci * 1024;
            size_t ce = cs + 1024 < n ? cs + 1024 : n;
            int is_last = (ci == chunks - 1);
            uint32_t cv[8];
            memcpy(cv, B3_IV, sizeof(cv));
            for (size_t pos = cs; pos < ce; pos += 64) {
                size_t end = pos + 64 < ce ? pos + 64 : ce;
                uint32_t fl = (pos == cs ? 1u : 0u);
                if (end == ce) {
                    fl |= 2u;
                    if (is_last && sp == 0) fl |= 8u;
                }
                uint32_t next[8];
                b3_compress(cv, data + pos, end - pos, (uint64_t)ci, fl, next);
                memcpy(cv, next, sizeof(cv));
            }
            if (!is_last) {
                uint64_t tc = (uint64_t)(ci + 1);
                while ((tc & 1) == 0) {
                    sp--;
                    uint8_t blk[64];
                    memcpy(blk, stack[sp], 32);
                    memcpy(blk + 32, cv, 32);
                    uint32_t next[8];
                    b3_compress(B3_IV, blk, 64, 0, 4u, next);
                    memcpy(cv, next, sizeof(cv));
                    tc >>= 1;
                }
                memcpy(stack[sp++], cv, 32);
            } else {
                while (sp > 1) {
                    sp--;
                    uint8_t blk[64];
                    memcpy(blk, stack[sp], 32);
                    memcpy(blk + 32, cv, 32);
                    uint32_t next[8];
                    b3_compress(B3_IV, blk, 64, 0, 4u, next);
                    memcpy(cv, next, sizeof(cv));
                }
                sp--;
                uint8_t blk[64];
                memcpy(blk, stack[sp], 32);
                memcpy(blk + 32, cv, 32);
                b3_compress(B3_IV, blk, 64, 0, 4u | 8u, res);
            }
        }
    }
    uint64_t out64 = ((uint64_t)res[0]) | (((uint64_t)res[1]) << 32);
    return out64 & 0x0000FFFFFFFFFFFFull;
}

/* ---------------- Char helpers ---------------- */
static inline int is_dig(uint8_t c) { return c >= '0' && c <= '9'; }
static inline int is_alp(uint8_t c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }
static inline int is_aln(uint8_t c) { return is_dig(c) || is_alp(c); }
static inline int is_spc(uint8_t c) { return c == ' ' || c == '\t' || c == '\n' || c == '\r'; }
static inline uint8_t to_low(uint8_t c) { return (c >= 'A' && c <= 'Z') ? (uint8_t)(c + 32) : c; }

static int has_ci(const uint8_t *hay, size_t hlen, const char *needle, size_t nlen) {
    if (nlen > hlen) return 0;
    uint8_t f = (uint8_t)needle[0];
    size_t lim = hlen - nlen + 1;
    for (size_t i = 0; i < lim; i++) {
        if (to_low(hay[i]) == f) {
            size_t j = 1;
            while (j < nlen && to_low(hay[i + j]) == (uint8_t)needle[j]) j++;
            if (j == nlen) return 1;
        }
    }
    return 0;
}

static int ends_ci(const uint8_t *s, size_t len, const char *suf, size_t slen) {
    if (slen > len) return 0;
    const uint8_t *p = s + len - slen;
    for (size_t i = 0; i < slen; i++) {
        if (to_low(p[i]) != (uint8_t)suf[i]) return 0;
    }
    return 1;
}

static int is_bot_line(const uint8_t *line, size_t len) {
    return has_ci(line, len, "bot", 3) || has_ci(line, len, "crawl", 5)
        || has_ci(line, len, "spider", 6) || has_ci(line, len, "curl", 4)
        || has_ci(line, len, "python", 6) || has_ci(line, len, "wget", 4)
        || has_ci(line, len, "headless", 8) || has_ci(line, len, "scanner", 7);
}

static int is_static_path(const uint8_t *p, size_t len) {
    return ends_ci(p, len, ".js", 3) || ends_ci(p, len, ".css", 4)
        || ends_ci(p, len, ".png", 4) || ends_ci(p, len, ".jpg", 4)
        || ends_ci(p, len, ".svg", 4) || ends_ci(p, len, ".ico", 4)
        || ends_ci(p, len, ".woff2", 6) || ends_ci(p, len, ".map", 4)
        || ends_ci(p, len, ".webp", 5) || ends_ci(p, len, ".avif", 5);
}

static int is_stream_path(const uint8_t *p, size_t len) {
    return memmem(p, len, "/ws", 3) || memmem(p, len, "/sse", 4) || memmem(p, len, "/stream", 7);
}

static const char *const NAME_WORDS[] = {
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
};
static const size_t N_NAME_WORDS = sizeof(NAME_WORDS) / sizeof(NAME_WORDS[0]);

static const char *const VERB_WORDS[] = {
    "search", "list", "top", "new", "all", "me", "stats", "history", "live", "settings", "login", "logout",
    "register", "edit", "delete", "request", "session",
};
static const size_t N_VERB_WORDS = sizeof(VERB_WORDS) / sizeof(VERB_WORDS[0]);

static int in_word_list(const uint8_t *w, size_t len, const char *const *list, size_t nlist) {
    for (size_t i = 0; i < nlist; i++) {
        size_t wl = strlen(list[i]);
        if (wl == len && memcmp(w, list[i], len) == 0) return 1;
    }
    return 0;
}

static int names_follow(const uint8_t *w, size_t len) {
    if (in_word_list(w, len, NAME_WORDS, N_NAME_WORDS)) return 1;
    size_t st = 0;
    for (size_t i = 0; i <= len; i++) {
        if (i == len || w[i] == '-' || w[i] == '_') {
            if (in_word_list(w + st, i - st, NAME_WORDS, N_NAME_WORDS)) return 1;
            st = i + 1;
        }
    }
    return 0;
}

static int is_opaque(const uint8_t *w, size_t len) {
    if (len < 12) return 0;
    if (memchr(w, '-', len) || memchr(w, '_', len)) return 0;
    size_t vowels = 0, run = 0, longest = 0;
    int hex = 1;
    for (size_t i = 0; i < len; i++) {
        uint8_t c = w[i];
        if (c < 'a' || c > 'f') hex = 0;
        if (c == 'a' || c == 'e' || c == 'i' || c == 'o' || c == 'u' || c == 'y') {
            vowels++;
            run = 0;
        } else {
            run++;
            if (run > longest) longest = run;
        }
    }
    return hex || longest >= 6 || vowels * 4 < len;
}

static void seg_shape(const uint8_t *p, size_t len, const uint8_t **op, size_t *olen) {
    int digs = 1;
    for (size_t i = 0; i < len; i++) if (!is_dig(p[i])) { digs = 0; break; }
    if (digs) { *op = (const uint8_t *)"{x}"; *olen = 3; return; }
    if (len == 2 && p[0] == 'v' && is_dig(p[1])) { *op = p; *olen = len; return; }
    if (len > 32) { *op = (const uint8_t *)"{x}"; *olen = 3; return; }
    size_t dots = 0;
    for (size_t i = 0; i < len; i++) {
        uint8_t c = p[i];
        if (c == '.') dots++;
        else if (!((c >= 'a' && c <= 'z') || c == '_' || c == '-')) { *op = (const uint8_t *)"{x}"; *olen = 3; return; }
    }
    if (dots > 0) {
        int ok = (len >= 5 && memcmp(p + len - 5, ".json", 5) == 0)
            || (len >= 4 && memcmp(p + len - 4, ".xml", 4) == 0)
            || (len >= 4 && memcmp(p + len - 4, ".txt", 4) == 0)
            || (len >= 4 && memcmp(p + len - 4, ".php", 4) == 0)
            || (len >= 5 && memcmp(p + len - 5, ".html", 5) == 0);
        if (!ok) { *op = (const uint8_t *)"{x}"; *olen = 3; return; }
    }
    const uint8_t *dot = (const uint8_t *)memchr(p, '.', len);
    size_t hlen = dot ? (size_t)(dot - p) : len;
    if (is_opaque(p, hlen)) { *op = (const uint8_t *)"{x}"; *olen = 3; return; }
    *op = p; *olen = len;
}

static size_t build_route(const uint8_t *path, size_t len, uint8_t out[512]) {
    const uint8_t *sp[MAX_SEGMENTS + 1];
    size_t sl[MAX_SEGMENTS + 1];
    size_t n = 0, i = 0;
    while (i < len) {
        while (i < len && path[i] == '/') i++;
        if (i >= len) break;
        size_t j = i;
        while (j < len && path[j] != '/') j++;
        const uint8_t *part = path + i;
        size_t plen = j - i;
        i = j;
        if (n == MAX_SEGMENTS) {
            sp[n] = (const uint8_t *)"...";
            sl[n] = 3;
            n++;
            break;
        }
        const uint8_t *sh;
        size_t shlen;
        seg_shape(part, plen, &sh, &shlen);
        int same = (sh == part && shlen == plen);
        int named = same && n > 0 && names_follow(sp[n - 1], sl[n - 1])
            && !in_word_list(part, plen, VERB_WORDS, N_VERB_WORDS)
            && !names_follow(part, plen);
        if (named) { sp[n] = (const uint8_t *)"{x}"; sl[n] = 3; }
        else { sp[n] = sh; sl[n] = shlen; }
        n++;
    }
    if (n == 0) { out[0] = '/'; return 1; }
    size_t pos = 0;
    for (size_t k = 0; k < n && pos + 1 + sl[k] < 512; k++) {
        out[pos++] = '/';
        memcpy(out + pos, sp[k], sl[k]);
        pos += sl[k];
    }
    return pos;
}

static int parse_rt_ms(const uint8_t *b, size_t len, uint64_t *out) {
    size_t i = 0, digs = 0;
    uint64_t whole = 0, frac = 0, scale = 100;
    while (i < len && is_dig(b[i])) {
        whole = whole * 10 + (uint64_t)(b[i] - '0');
        digs++; i++;
    }
    if (i < len && b[i] == '.') {
        i++;
        while (i < len && is_dig(b[i])) {
            if (scale > 0) { frac += (uint64_t)(b[i] - '0') * scale; scale /= 10; }
            digs++; i++;
        }
    }
    if (digs == 0) return 0;
    *out = whole * 1000 + frac;
    return 1;
}

/* Open-addressing route table */
typedef struct {
    char *key;
    size_t klen;
    uint64_t *vals;
    size_t len, cap;
} RouteSlot;

static uint64_t fnv1a(const uint8_t *p, size_t n) {
    uint64_t h = 14695981039346656037ull;
    for (size_t i = 0; i < n; i++) { h ^= p[i]; h *= 1099511628211ull; }
    return h;
}

static int cmp_u64(const void *a, const void *b) {
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return (x > y) - (x < y);
}

static void bench_logs(const char *path) {
    size_t total_bytes = 0;
    uint8_t *data = read_all(path, &total_bytes);
    double t0 = now_ms();

    size_t cap = 256, mask = cap - 1;
    RouteSlot *tab = (RouteSlot *)calloc(cap, sizeof(RouteSlot));
    uint64_t lines = 0, kept = 0;
    uint8_t rbuf[512];

    size_t pos = 0;
    while (pos < total_bytes) {
        uint8_t *nl = (uint8_t *)memchr(data + pos, '\n', total_bytes - pos);
        size_t end = nl ? (size_t)(nl - data) : total_bytes;
        if (end > pos) {
            lines++;
            const uint8_t *line = data + pos;
            size_t llen = end - pos;
            if (llen >= 20) {
                const uint8_t *q1 = (const uint8_t *)memchr(line, '"', llen);
                if (q1) {
                    size_t off1 = (size_t)(q1 - line) + 1;
                    const uint8_t *sp1 = (const uint8_t *)memchr(line + off1, ' ', llen - off1);
                    if (sp1) {
                        size_t off2 = (size_t)(sp1 - line) + 1;
                        const uint8_t *sp2 = (const uint8_t *)memchr(line + off2, ' ', llen - off2);
                        if (sp2) {
                            size_t off3 = (size_t)(sp2 - line) + 1;
                            const uint8_t *q2 = (const uint8_t *)memchr(line + off3, '"', llen - off3);
                            if (q2) {
                                size_t st = (size_t)(q2 - line) + 2;
                                if (st + 3 <= llen
                                    && !(line[st] == '4' && line[st + 1] == '9' && line[st + 2] == '9')
                                    && !(line[st] == '1' && line[st + 1] == '0' && line[st + 2] == '1')) {
                                    const uint8_t *rt = (const uint8_t *)memmem(line + (q2 - line), llen - (size_t)(q2 - line), " rt=", 4);
                                    uint64_t ms = 0;
                                    if (rt && parse_rt_ms(rt + 4, llen - (size_t)(rt + 4 - line), &ms)) {
                                        const uint8_t *rp = line + off2;
                                        size_t rlen = (size_t)(sp2 - rp);
                                        for (size_t k = 0; k < rlen; k++) {
                                            if (rp[k] == '?' || rp[k] == '#') { rlen = k; break; }
                                        }
                                        if (rlen > 0 && !is_static_path(rp, rlen) && !is_stream_path(rp, rlen) && !is_bot_line(line, llen)) {
                                            kept++;
                                            size_t rbl = build_route(rp, rlen, rbuf);
                                            uint64_t h = fnv1a(rbuf, rbl);
                                            size_t idx = h & mask;
                                            while (tab[idx].key && (tab[idx].klen != rbl || memcmp(tab[idx].key, rbuf, rbl) != 0)) {
                                                idx = (idx + 1) & mask;
                                            }
                                            if (!tab[idx].key) {
                                                tab[idx].key = (char *)malloc(rbl);
                                                memcpy(tab[idx].key, rbuf, rbl);
                                                tab[idx].klen = rbl;
                                                tab[idx].cap = 256;
                                                tab[idx].vals = (uint64_t *)malloc(tab[idx].cap * sizeof(uint64_t));
                                            }
                                            if (tab[idx].len == tab[idx].cap) {
                                                tab[idx].cap *= 2;
                                                tab[idx].vals = (uint64_t *)realloc(tab[idx].vals, tab[idx].cap * sizeof(uint64_t));
                                            }
                                            tab[idx].vals[tab[idx].len++] = ms;
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        pos = end + 1;
    }

    uint64_t route_count = 0, top_p95 = 0;
    for (size_t i = 0; i < cap; i++) {
        if (!tab[i].key) continue;
        if (tab[i].len >= ROUTE_MIN) {
            route_count++;
            qsort(tab[i].vals, tab[i].len, sizeof(uint64_t), cmp_u64);
            size_t rank = (tab[i].len * 95 + 99) / 100;
            uint64_t p95 = tab[i].vals[rank - 1];
            if (p95 > top_p95) top_p95 = p95;
        }
        free(tab[i].key);
        free(tab[i].vals);
    }
    double parse_ms = now_ms() - t0;
    printf("{\"engine\":\"c-gcc-o3\",\"lines\":%llu,\"bytes\":%zu,\"kept\":%llu,\"routes\":%llu,\"top_p95_ms\":%llu,\"parse_ms\":%.3f}\n",
           (unsigned long long)lines, total_bytes, (unsigned long long)kept,
           (unsigned long long)route_count, (unsigned long long)top_p95, parse_ms);
    free(tab);
    free(data);
}

/* ---------------- SQL scrubber + identity + title + BLAKE3 ---------------- */
typedef struct { uint8_t *d; size_t len, cap; } Buf;
static inline void buf_reserve(Buf *b, size_t need) {
    if (b->len + need > b->cap) {
        size_t nc = b->cap ? b->cap * 2 : 1024;
        while (nc < b->len + need) nc *= 2;
        b->d = (uint8_t *)realloc(b->d, nc);
        b->cap = nc;
    }
}
static inline void buf_push(Buf *b, uint8_t c) { buf_reserve(b, 1); b->d[b->len++] = c; }
static inline void buf_append(Buf *b, const uint8_t *p, size_t n) { buf_reserve(b, n); memcpy(b->d + b->len, p, n); b->len += n; }

static void scrub_sql(const uint8_t *sql, size_t n, Buf *out) {
    out->len = 0;
    size_t i = 0;
    while (i < n) {
        uint8_t c = sql[i];
        if (c == '\'') {
            i++;
            while (i < n) {
                uint8_t bc = sql[i];
                if (bc == '\\') i += 2;
                else if (bc != '\'') i++;
                else if (i + 1 < n && sql[i + 1] == '\'') i += 2;
                else { i++; break; }
            }
            buf_push(out, '?');
        } else if (c == '$') {
            size_t j = i + 1;
            while (j < n && (is_aln(sql[j]) || sql[j] == '_')) j++;
            int tag = (j < n && sql[j] == '$' && (j == i + 1 || !is_dig(sql[i + 1])));
            if (!tag) {
                buf_append(out, sql + i, j - i);
                i = j;
            } else {
                const uint8_t *mark = sql + i;
                size_t mlen = j - i + 1;
                const uint8_t *found = (const uint8_t *)memmem(sql + j + 1, n - (j + 1), mark, mlen);
                buf_push(out, '?');
                i = found ? (size_t)(found - sql) + mlen : n;
            }
        } else if (c == '"') {
            const uint8_t *q = (const uint8_t *)memchr(sql + i + 1, '"', n - (i + 1));
            size_t end = q ? (size_t)(q - sql) + 1 : n;
            buf_append(out, sql + i, end - i);
            i = end;
        } else if (c == '/' && i + 1 < n && sql[i + 1] == '*') {
            const uint8_t *e = (const uint8_t *)memmem(sql + i + 2, n - (i + 2), "*/", 2);
            i = e ? (size_t)(e - sql) + 2 : n;
            if (out->len > 0 && out->d[out->len - 1] != ' ') buf_push(out, ' ');
        } else if (c == '-' && i + 1 < n && sql[i + 1] == '-') {
            const uint8_t *e = (const uint8_t *)memchr(sql + i, '\n', n - i);
            i = e ? (size_t)(e - sql) : n;
            if (out->len > 0 && out->d[out->len - 1] != ' ') buf_push(out, ' ');
        } else if (is_spc(c)) {
            if (out->len > 0 && out->d[out->len - 1] != ' ') buf_push(out, ' ');
            i++;
        } else if (is_dig(c) && !(out->len > 0 && (is_aln(out->d[out->len - 1]) || out->d[out->len - 1] == '_' || out->d[out->len - 1] == '$'))) {
            while (i < n && (is_aln(sql[i]) || sql[i] == '.')) i++;
            buf_push(out, '?');
        } else {
            buf_push(out, c);
            i++;
        }
    }
    while (out->len > 0 && is_spc(out->d[out->len - 1])) out->len--;
}

static size_t first_chars(const uint8_t *b, size_t n, size_t max) {
    size_t seen = 0;
    for (size_t i = 0; i < n; i++) {
        if ((b[i] & 0xC0) == 0x80) continue;
        if (seen == max) return i;
        seen++;
    }
    return n;
}

static int replace_all(const Buf *src, const char *from, size_t flen, const char *to, size_t tlen, Buf *dst) {
    int changed = 0;
    dst->len = 0;
    size_t i = 0;
    while (i < src->len) {
        if (i + flen <= src->len && memcmp(src->d + i, from, flen) == 0) {
            buf_append(dst, (const uint8_t *)to, tlen);
            i += flen;
            changed = 1;
        } else {
            buf_push(dst, src->d[i]);
            i++;
        }
    }
    return changed;
}

static void query_identity(const Buf *sc, Buf *a, Buf *b) {
    size_t head = first_chars(sc->d, sc->len, IDENTITY_CHARS);
    a->len = 0;
    size_t i = 0;
    while (i < head) {
        if (sc->d[i] == '$' && i + 1 < head && is_dig(sc->d[i + 1])) {
            i++;
            while (i < head && is_dig(sc->d[i])) i++;
            buf_push(a, '?');
        } else {
            buf_push(a, sc->d[i]);
            i++;
        }
    }
    static const struct { const char *f; size_t fl; const char *t; size_t tl; } rules[4] = {
        {"?, ?", 4, "?", 1},
        {"?,?", 3, "?", 1},
        {"(?), (?)", 8, "(?)", 3},
        {"(?),(?)", 7, "(?)", 3},
    };
    for (int r = 0; r < 4; r++) {
        while (replace_all(a, rules[r].f, rules[r].fl, rules[r].t, rules[r].tl, b)) {
            Buf tmp = *a; *a = *b; *b = tmp;
        }
    }
}

static int ci_eq(const uint8_t *a, size_t alen, const char *b) {
    size_t blen = strlen(b);
    if (alen != blen) return 0;
    for (size_t i = 0; i < alen; i++) if (to_low(a[i]) != (uint8_t)b[i]) return 0;
    return 1;
}

static int ci_eq_slice(const uint8_t *a, size_t alen, const uint8_t *b, size_t blen) {
    if (alen != blen) return 0;
    for (size_t i = 0; i < alen; i++) if (to_low(a[i]) != to_low(b[i])) return 0;
    return 1;
}

typedef struct { size_t off, len; } Slice;

static size_t query_title_len(const uint8_t *sql, size_t n) {
    if (n <= TITLE_MAX) return n;
    Slice words[512];
    size_t nw = 0;
    int quoted = 0;
    size_t i = 0;
    while (i < n && nw < 510) {
        uint8_t c = sql[i];
        if (quoted || c == '"' || is_aln(c) || c == '_' || c == '.' || c == '$' || c >= 128) {
            size_t st = i;
            while (i < n) {
                uint8_t ch = sql[i];
                if (ch == '"') quoted = !quoted;
                if (quoted || ch == '"' || is_aln(ch) || ch == '_' || ch == '.' || ch == '$' || ch >= 128) i++;
                else break;
            }
            words[nw++] = (Slice){st, i - st};
        } else {
            if (c == '(' || c == ')' || c == ',') words[nw++] = (Slice){i, 1};
            i++;
        }
    }
    Slice own[32];
    size_t nown = 0;
    for (size_t k = 1; k < nw; k++) {
        if (!ci_eq(sql + words[k].off, words[k].len, "as")) continue;
        size_t at = k + 1;
        while (at < nw && (ci_eq(sql + words[at].off, words[at].len, "not") || ci_eq(sql + words[at].off, words[at].len, "materialized"))) at++;
        if (at >= nw || words[at].len != 1 || sql[words[at].off] != '(') continue;
        size_t nm = k - 1;
        if (words[nm].len == 1 && sql[words[nm].off] == ')') {
            while (nm > 0 && !(words[nm].len == 1 && sql[words[nm].off] == '(')) nm--;
            if (nm > 0) nm--;
        }
        if (nown < 32) own[nown++] = words[nm];
    }
    Slice opened[64];
    size_t nopen = 0;
    Slice named[32];
    size_t nnamed = 0;
    size_t reads_len = 0;
    for (size_t k = 0; k < nw; k++) {
        const uint8_t *wp = sql + words[k].off;
        size_t wl = words[k].len;
        const uint8_t *bp = k > 0 ? sql + words[k - 1].off : (const uint8_t *)"";
        size_t bl = k > 0 ? words[k - 1].len : 0;
        if (wl == 1 && wp[0] == '(') {
            if (nopen < 64) opened[nopen++] = k > 0 ? words[k - 1] : (Slice){0, 0};
        } else if (wl == 1 && wp[0] == ')') {
            if (nopen > 0) nopen--;
        } else if (ci_eq(wp, wl, "from") || ci_eq(wp, wl, "join") || ci_eq(wp, wl, "into") || ci_eq(wp, wl, "update")) {
            int is_from = ci_eq(wp, wl, "from");
            int is_into = ci_eq(wp, wl, "into");
            if (is_from) {
                if (ci_eq(bp, bl, "distinct")) continue;
                if (nopen > 0) {
                    const uint8_t *fp = sql + opened[nopen - 1].off;
                    size_t fl = opened[nopen - 1].len;
                    if (ci_eq(fp, fl, "extract") || ci_eq(fp, fl, "substring") || ci_eq(fp, fl, "trim") || ci_eq(fp, fl, "overlay")) continue;
                }
            }
            size_t at = k + 1;
            if (at < nw && (ci_eq(sql + words[at].off, words[at].len, "only") || ci_eq(sql + words[at].off, words[at].len, "lateral"))) at++;
            if (at >= nw) continue;
            const uint8_t *np = sql + words[at].off;
            size_t nl = words[at].len;
            int called = !is_into && at + 1 < nw && words[at + 1].len == 1 && sql[words[at + 1].off] == '(';
            int is_nm = nl > 0 && (is_alp(np[0]) || np[0] == '_' || np[0] == '"' || np[0] >= 128);
            int res = ci_eq(np, nl, "select") || ci_eq(np, nl, "set") || ci_eq(np, nl, "of")
                || ci_eq(np, nl, "skip") || ci_eq(np, nl, "nowait") || ci_eq(np, nl, "unnest")
                || ci_eq(np, nl, "values") || ci_eq(np, nl, "where") || ci_eq(np, nl, "the");
            int in_own = 0;
            for (size_t o = 0; o < nown; o++) if (ci_eq_slice(np, nl, sql + own[o].off, own[o].len)) { in_own = 1; break; }
            int in_nm = 0;
            for (size_t m = 0; m < nnamed; m++) if (words[at].len == named[m].len && memcmp(np, sql + named[m].off, nl) == 0) { in_nm = 1; break; }
            if (called || !is_nm || res || in_own || in_nm) continue;
            size_t one_len = wl + 1 + nl;
            if (reads_len + one_len > NAMES_MAX) break;
            reads_len += 1 + one_len;
            if (nnamed < 32) named[nnamed++] = words[at];
        }
    }
    if (reads_len == 0) return TITLE_MAX;
    size_t lim = TITLE_MAX > reads_len + 6 ? TITLE_MAX - reads_len - 6 : 0;
    if (lim > n) lim = n;
    size_t end = lim;
    while (end > 0 && end < n && sql[end] != ' ') end--;
    return end + 6 + reads_len;
}

static volatile size_t g_sink = 0;

static void bench_sql(const char *path) {
    size_t total_bytes = 0;
    uint8_t *data = read_all(path, &total_bytes);
    double t0 = now_ms();

    /* Open-addressing set of 48-bit fingerprints (sentinel = 0xFFFFFFFFFFFFFFFF) */
    size_t cap = 4096, mask = cap - 1, unique = 0;
    uint64_t *set = (uint64_t *)malloc(cap * sizeof(uint64_t));
    memset(set, 0xFF, cap * sizeof(uint64_t));

    Buf sc = {0}, ia = {0}, ib = {0}, kb = {0};
    uint64_t queries = 0;
    size_t title_acc = 0;
    const uint8_t *prefix = (const uint8_t *)"bench/pg\nquery\n";

    size_t pos = 0;
    while (pos < total_bytes) {
        uint8_t *nl = (uint8_t *)memchr(data + pos, '\n', total_bytes - pos);
        size_t end = nl ? (size_t)(nl - data) : total_bytes;
        if (end > pos) {
            queries++;
            scrub_sql(data + pos, end - pos, &sc);
            query_identity(&sc, &ia, &ib);
            title_acc += query_title_len(sc.d, sc.len);
            kb.len = 0;
            buf_append(&kb, prefix, 15);
            buf_append(&kb, ia.d, ia.len);
            uint64_t fp = blake3_fp48(kb.d, kb.len);
            if (unique * 2 >= cap) {
                size_t ncap = cap * 2, nmask = ncap - 1;
                uint64_t *nset = (uint64_t *)malloc(ncap * sizeof(uint64_t));
                memset(nset, 0xFF, ncap * sizeof(uint64_t));
                for (size_t j = 0; j < cap; j++) {
                    if (set[j] == ~0ull) continue;
                    size_t idx = (set[j] * 11400714819323198485ull) & nmask;
                    while (nset[idx] != ~0ull) idx = (idx + 1) & nmask;
                    nset[idx] = set[j];
                }
                free(set); set = nset; cap = ncap; mask = nmask;
            }
            size_t idx = (fp * 11400714819323198485ull) & mask;
            while (set[idx] != ~0ull && set[idx] != fp) idx = (idx + 1) & mask;
            if (set[idx] == ~0ull) { set[idx] = fp; unique++; }
        }
        pos = end + 1;
    }
    g_sink = title_acc;
    double parse_ms = now_ms() - t0;
    printf("{\"engine\":\"c-gcc-o3\",\"queries\":%llu,\"bytes\":%zu,\"unique_shapes\":%zu,\"parse_ms\":%.3f}\n",
           (unsigned long long)queries, total_bytes, unique, parse_ms);
    free(sc.d); free(ia.d); free(ib.d); free(kb.d); free(set); free(data);
}

int main(int argc, char **argv) {
    if (argc != 3) { fprintf(stderr, "usage: c_bench --logs|--sql <file>\n"); return 2; }
    if (strcmp(argv[1], "--logs") == 0) bench_logs(argv[2]);
    else if (strcmp(argv[1], "--sql") == 0) bench_sql(argv[2]);
    else { fprintf(stderr, "usage: c_bench --logs|--sql <file>\n"); return 2; }
    return 0;
}
