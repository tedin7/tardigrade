// go_bench.go — Go 1.24 RE2 regexp competitor for tardigrade benchmarks.
// Models Go observability agents (Grafana Alloy / Beszel / Coroot) using stdlib regexp (RE2).
// Compile: go build -o /tmp/tardigrade-bench/go_bench bench/competitors/go_bench.go
package main

import (
	"bytes"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math/bits"
	"os"
	"regexp"
	"sort"
	"strings"
	"time"
)

const (
	routeMin      = 5
	maxSegments   = 6
	identityChars = 700
	titleMax      = 400
	namesMax      = 160
)

var (
	logLineRE     = regexp.MustCompile(`"[^ ]+ ([^ ?#]+)(?:[?#][^ ]*)? [^"]*" (\d{3}).*? rt=([0-9]+(?:\.[0-9]*)?)`)
	botRE         = regexp.MustCompile(`(?i)bot|crawl|spider|curl|python|wget|headless|scanner`)
	staticRE      = regexp.MustCompile(`(?i)\.(?:js|css|png|jpg|svg|ico|woff2|map|webp|avif)$`)
	streamRE      = regexp.MustCompile(`/ws|/sse|/stream`)
	dollarParamRE = regexp.MustCompile(`\$[0-9]+`)
	b3IV          = [8]uint32{
		0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
		0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
	}
	b3Perm = [16]int{2, 6, 3, 10, 7, 0, 4, 13, 1, 11, 12, 5, 9, 14, 15, 8}
)

var namesWords = map[string]struct{}{
	"player": {}, "players": {}, "clan": {}, "clans": {}, "u": {}, "member": {}, "members": {}, "team": {}, "teams": {},
	"giocatore": {}, "giocatori": {}, "joueur": {}, "joueurs": {}, "spieler": {}, "gracz": {}, "speler": {},
	"station": {}, "stations": {}, "stazione": {}, "stazioni": {}, "gare": {}, "gares": {}, "bahnhof": {},
	"estacion": {}, "stacja": {}, "comune": {}, "comuni": {}, "commune": {}, "city": {}, "citta": {},
	"user": {}, "users": {}, "profile": {}, "profiles": {}, "account": {}, "accounts": {}, "utente": {}, "utenti": {},
	"profilo": {}, "profili": {}, "benutzer": {}, "nutzer": {}, "profil": {}, "konto": {}, "utilisateur": {},
	"utilisateurs": {}, "compte": {}, "uzytkownik": {}, "uzytkownicy": {}, "gebruiker": {}, "gebruikers": {},
	"profiel": {}, "profielen": {},
	"reset": {}, "token": {}, "verify": {}, "invite": {}, "share": {}, "password": {}, "confirm": {}, "activate": {},
	"unsubscribe": {}, "reimposta": {}, "verifica": {}, "invito": {}, "invita": {}, "condividi": {},
	"zurucksetzen": {}, "zuruecksetzen": {}, "passwort": {}, "verifizieren": {}, "bestaetigen": {}, "einladung": {},
	"einladen": {}, "teilen": {}, "reinitialiser": {}, "reinitialisation": {}, "verifier": {}, "invitation": {},
	"inviter": {}, "partager": {}, "partage": {}, "weryfikacja": {}, "zaproszenie": {}, "udostepnij": {},
	"herstellen": {}, "wachtwoord": {}, "verifieren": {}, "uitnodiging": {}, "uitnodigen": {}, "delen": {},
}

var verbWords = map[string]struct{}{
	"search": {}, "list": {}, "top": {}, "new": {}, "all": {}, "me": {}, "stats": {}, "history": {}, "live": {},
	"settings": {}, "login": {}, "logout": {}, "register": {}, "edit": {}, "delete": {}, "request": {}, "session": {},
}

func b3G(s *[16]uint32, a, b, c, d int, mx, my uint32) {
	s[a] = s[a] + s[b] + mx
	s[d] = bits.RotateLeft32(s[d]^s[a], -16)
	s[c] = s[c] + s[d]
	s[b] = bits.RotateLeft32(s[b]^s[c], -12)
	s[a] = s[a] + s[b] + my
	s[d] = bits.RotateLeft32(s[d]^s[a], -8)
	s[c] = s[c] + s[d]
	s[b] = bits.RotateLeft32(s[b]^s[c], -7)
}

func b3Compress(cv [8]uint32, block []byte, blen uint32, counter uint64, flags uint32) [8]uint32 {
	var buf [64]byte
	copy(buf[:], block)
	var m [16]uint32
	for i := 0; i < 16; i++ {
		m[i] = binary.LittleEndian.Uint32(buf[i*4 : i*4+4])
	}
	s := [16]uint32{
		cv[0], cv[1], cv[2], cv[3], cv[4], cv[5], cv[6], cv[7],
		b3IV[0], b3IV[1], b3IV[2], b3IV[3],
		uint32(counter), uint32(counter >> 32), blen, flags,
	}
	for r := 0; r < 7; r++ {
		b3G(&s, 0, 4, 8, 12, m[0], m[1])
		b3G(&s, 1, 5, 9, 13, m[2], m[3])
		b3G(&s, 2, 6, 10, 14, m[4], m[5])
		b3G(&s, 3, 7, 11, 15, m[6], m[7])
		b3G(&s, 0, 5, 10, 15, m[8], m[9])
		b3G(&s, 1, 6, 11, 12, m[10], m[11])
		b3G(&s, 2, 7, 8, 13, m[12], m[13])
		b3G(&s, 3, 4, 9, 14, m[14], m[15])
		if r < 6 {
			var nm [16]uint32
			for i := 0; i < 16; i++ {
				nm[i] = m[b3Perm[i]]
			}
			m = nm
		}
	}
	var out [8]uint32
	for i := 0; i < 8; i++ {
		out[i] = s[i] ^ s[i+8]
	}
	return out
}

func b3Parent(left, right [8]uint32, flags uint32) [8]uint32 {
	var blk [64]byte
	for i := 0; i < 8; i++ {
		binary.LittleEndian.PutUint32(blk[i*4:], left[i])
		binary.LittleEndian.PutUint32(blk[32+i*4:], right[i])
	}
	return b3Compress(b3IV, blk[:], 64, 0, flags)
}

func blake3Hex12(data []byte) string {
	n := len(data)
	var out [8]uint32
	if n <= 1024 {
		cv := b3IV
		if n == 0 {
			out = b3Compress(cv, nil, 0, 0, 1|2|8)
		} else {
			for pos := 0; pos < n; pos += 64 {
				end := pos + 64
				if end > n {
					end = n
				}
				var fl uint32
				if pos == 0 {
					fl |= 1
				}
				if end == n {
					fl |= 2 | 8
				}
				cv = b3Compress(cv, data[pos:end], uint32(end-pos), 0, fl)
			}
			out = cv
		}
	} else {
		var stack [][8]uint32
		chunks := (n + 1023) / 1024
		for ci := 0; ci < chunks; ci++ {
			cs := ci * 1024
			ce := cs + 1024
			if ce > n {
				ce = n
			}
			isLast := ci == chunks-1
			cv := b3IV
			for pos := cs; pos < ce; pos += 64 {
				end := pos + 64
				if end > ce {
					end = ce
				}
				var fl uint32
				if pos == cs {
					fl |= 1
				}
				if end == ce {
					fl |= 2
					if isLast && len(stack) == 0 {
						fl |= 8
					}
				}
				cv = b3Compress(cv, data[pos:end], uint32(end-pos), uint64(ci), fl)
			}
			if !isLast {
				tc := uint64(ci + 1)
				for (tc & 1) == 0 {
					left := stack[len(stack)-1]
					stack = stack[:len(stack)-1]
					cv = b3Parent(left, cv, 4)
					tc >>= 1
				}
				stack = append(stack, cv)
			} else {
				for len(stack) > 1 {
					left := stack[len(stack)-1]
					stack = stack[:len(stack)-1]
					cv = b3Parent(left, cv, 4)
				}
				left := stack[len(stack)-1]
				out = b3Parent(left, cv, 4|8)
			}
		}
	}
	var b [8]byte
	binary.LittleEndian.PutUint32(b[0:4], out[0])
	binary.LittleEndian.PutUint32(b[4:8], out[1])
	return hex.EncodeToString(b[:6])
}

func isDigit(c byte) bool { return c >= '0' && c <= '9' }
func isAlpha(c byte) bool { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') }
func isAlnum(c byte) bool { return isDigit(c) || isAlpha(c) }
func isSpace(c byte) bool { return c == ' ' || c == '\t' || c == '\n' || c == '\r' }

func isOpaque(w string) bool {
	if len(w) < 12 || strings.IndexByte(w, '-') >= 0 || strings.IndexByte(w, '_') >= 0 {
		return false
	}
	vowels := 0
	run := 0
	longest := 0
	isHex := true
	for i := 0; i < len(w); i++ {
		c := w[i]
		if c < 'a' || c > 'f' {
			isHex = false
		}
		if c == 'a' || c == 'e' || c == 'i' || c == 'o' || c == 'u' || c == 'y' {
			vowels++
			run = 0
		} else {
			run++
			if run > longest {
				longest = run
			}
		}
	}
	return isHex || longest >= 6 || vowels*4 < len(w)
}

func segmentShape(p string) string {
	digits := true
	for i := 0; i < len(p); i++ {
		if !isDigit(p[i]) {
			digits = false
			break
		}
	}
	if digits {
		return "{x}"
	}
	if len(p) == 2 && p[0] == 'v' && isDigit(p[1]) {
		return p
	}
	if len(p) > 32 {
		return "{x}"
	}
	dots := 0
	for i := 0; i < len(p); i++ {
		c := p[i]
		if c == '.' {
			dots++
		} else if !((c >= 'a' && c <= 'z') || c == '_' || c == '-') {
			return "{x}"
		}
	}
	if dots > 0 && !(strings.HasSuffix(p, ".json") || strings.HasSuffix(p, ".xml") || strings.HasSuffix(p, ".txt") || strings.HasSuffix(p, ".php") || strings.HasSuffix(p, ".html")) {
		return "{x}"
	}
	head := p
	if di := strings.IndexByte(p, '.'); di >= 0 {
		head = p[:di]
	}
	if isOpaque(head) {
		return "{x}"
	}
	return p
}

func namesFollow(w string) bool {
	if _, ok := namesWords[w]; ok {
		return true
	}
	norm := strings.ReplaceAll(w, "_", "-")
	for _, part := range strings.Split(norm, "-") {
		if _, ok := namesWords[part]; ok {
			return true
		}
	}
	return false
}

func routeOf(path string) string {
	var segs [maxSegments + 1]string
	n := 0
	i := 0
	for i < len(path) {
		for i < len(path) && path[i] == '/' {
			i++
		}
		if i >= len(path) {
			break
		}
		j := i
		for j < len(path) && path[j] != '/' {
			j++
		}
		part := path[i:j]
		i = j
		if n == maxSegments {
			segs[n] = "..."
			n++
			break
		}
		sh := segmentShape(part)
		_, isVerb := verbWords[part]
		named := sh == part && n > 0 && namesFollow(segs[n-1]) && !isVerb && !namesFollow(part)
		if named {
			segs[n] = "{x}"
		} else {
			segs[n] = sh
		}
		n++
	}
	if n == 0 {
		return "/"
	}
	var sb strings.Builder
	for k := 0; k < n; k++ {
		sb.WriteByte('/')
		sb.WriteString(segs[k])
	}
	return sb.String()
}

func parseRtMs(b []byte) (uint64, bool) {
	if len(b) == 0 {
		return 0, false
	}
	var whole, frac uint64
	scale := uint64(100)
	digits := 0
	i := 0
	for i < len(b) && isDigit(b[i]) {
		whole = whole*10 + uint64(b[i]-'0')
		digits++
		i++
	}
	if i < len(b) && b[i] == '.' {
		i++
		for i < len(b) && isDigit(b[i]) {
			if scale > 0 {
				frac += uint64(b[i]-'0') * scale
				scale /= 10
			}
			digits++
			i++
		}
	}
	if digits == 0 {
		return 0, false
	}
	return whole*1000 + frac, true
}

func benchLogs(path string) {
	data, err := os.ReadFile(path)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	totalBytes := uint64(len(data))
	t0 := time.Now()
	var lines, kept uint64
	groups := make(map[string][]uint64, 64)

	pos := 0
	n := len(data)
	for pos < n {
		nl := bytes.IndexByte(data[pos:], '\n')
		var end int
		if nl < 0 {
			end = n
		} else {
			end = pos + nl
		}
		if end > pos {
			lines++
			line := data[pos:end]
			if len(line) >= 20 {
				m := logLineRE.FindSubmatch(line)
				if m != nil {
					st := m[2]
					if !(st[0] == '4' && st[1] == '9' && st[2] == '9') &&
						!(st[0] == '1' && st[1] == '0' && st[2] == '1') {
						rp := m[1]
						if len(rp) > 0 && !staticRE.Match(rp) && !streamRE.Match(rp) && !botRE.Match(line) {
							if ms, ok := parseRtMs(m[3]); ok {
								kept++
								rt := routeOf(string(rp))
								groups[rt] = append(groups[rt], ms)
							}
						}
					}
				}
			}
		}
		pos = end + 1
	}

	var routeCount, topP95 uint64
	for _, arr := range groups {
		if len(arr) < routeMin {
			continue
		}
		routeCount++
		sort.Slice(arr, func(i, j int) bool { return arr[i] < arr[j] })
		rank := (len(arr)*95 + 99) / 100
		p95 := arr[rank-1]
		if p95 > topP95 {
			topP95 = p95
		}
	}
	parseMs := float64(time.Since(t0).Nanoseconds()) / 1e6
	out := map[string]any{
		"engine":     "go1.24-re2",
		"lines":      lines,
		"bytes":      totalBytes,
		"kept":       kept,
		"routes":     routeCount,
		"top_p95_ms": topP95,
		"parse_ms":   float64(int(parseMs*1000+0.5)) / 1000.0,
	}
	b, _ := json.Marshal(out)
	fmt.Println(string(b))
}

func scrubSQL(sql []byte, out []byte) []byte {
	out = out[:0]
	n := len(sql)
	i := 0
	for i < n {
		c := sql[i]
		if c == '\'' {
			i++
			for i < n {
				bc := sql[i]
				if bc == '\\' {
					i += 2
				} else if bc != '\'' {
					i++
				} else if i+1 < n && sql[i+1] == '\'' {
					i += 2
				} else {
					i++
					break
				}
			}
			out = append(out, '?')
		} else if c == '$' {
			j := i + 1
			for j < n && (isAlnum(sql[j]) || sql[j] == '_') {
				j++
			}
			tag := j < n && sql[j] == '$' && (j == i+1 || !isDigit(sql[i+1]))
			if !tag {
				out = append(out, sql[i:j]...)
				i = j
			} else {
				mark := sql[i : j+1]
				pos := bytes.Index(sql[j+1:], mark)
				out = append(out, '?')
				if pos < 0 {
					i = n
				} else {
					i = j + 1 + pos + len(mark)
				}
			}
		} else if c == '"' {
			pos := bytes.IndexByte(sql[i+1:], '"')
			end := n
			if pos >= 0 {
				end = i + 1 + pos + 1
			}
			out = append(out, sql[i:end]...)
			i = end
		} else if c == '/' && i+1 < n && sql[i+1] == '*' {
			pos := bytes.Index(sql[i+2:], []byte("*/"))
			if pos < 0 {
				i = n
			} else {
				i = i + 2 + pos + 2
			}
			if len(out) > 0 && out[len(out)-1] != ' ' {
				out = append(out, ' ')
			}
		} else if c == '-' && i+1 < n && sql[i+1] == '-' {
			pos := bytes.IndexByte(sql[i:], '\n')
			if pos < 0 {
				i = n
			} else {
				i = i + pos
			}
			if len(out) > 0 && out[len(out)-1] != ' ' {
				out = append(out, ' ')
			}
		} else if isSpace(c) {
			if len(out) > 0 && out[len(out)-1] != ' ' {
				out = append(out, ' ')
			}
			i++
		} else if isDigit(c) && !(len(out) > 0 && (isAlnum(out[len(out)-1]) || out[len(out)-1] == '_' || out[len(out)-1] == '$')) {
			for i < n && (isAlnum(sql[i]) || sql[i] == '.') {
				i++
			}
			out = append(out, '?')
		} else {
			out = append(out, c)
			i++
		}
	}
	return bytes.Trim(out, " \t\n\r")
}

func firstChars(b []byte, max int) []byte {
	seen := 0
	for i := 0; i < len(b); i++ {
		if b[i]&0xC0 == 0x80 {
			continue
		}
		if seen == max {
			return b[:i]
		}
		seen++
	}
	return b
}

func queryIdentity(scrubbed []byte) []byte {
	head := firstChars(scrubbed, identityChars)
	res := dollarParamRE.ReplaceAll(head, []byte("?"))
	pairs := [][2][]byte{
		{[]byte("?, ?"), []byte("?")},
		{[]byte("?,?"), []byte("?")},
		{[]byte("(?), (?)"), []byte("(?)")},
		{[]byte("(?),(?)"), []byte("(?)")},
	}
	for _, p := range pairs {
		for bytes.Contains(res, p[0]) {
			res = bytes.ReplaceAll(res, p[0], p[1])
		}
	}
	return res
}

func takesFrom(fn string) bool {
	return fn == "extract" || fn == "substring" || fn == "trim" || fn == "overlay"
}

func isReserved(w string) bool {
	switch w {
	case "select", "set", "of", "skip", "nowait", "unnest", "values", "where", "the":
		return true
	}
	return false
}

func queryTitleLen(sql []byte) int {
	if len(sql) <= titleMax {
		return len(sql)
	}
	var words []string
	var cur []byte
	quoted := false
	for _, c := range sql {
		if c == '"' {
			quoted = !quoted
		}
		if quoted || c == '"' || isAlnum(c) || c == '_' || c == '.' || c == '$' || c >= 128 {
			cur = append(cur, c)
			continue
		}
		if len(cur) > 0 {
			words = append(words, string(cur))
			cur = cur[:0]
		}
		if c == '(' || c == ')' || c == ',' {
			words = append(words, string(c))
		}
	}
	if len(cur) > 0 {
		words = append(words, string(cur))
	}
	own := make(map[string]struct{}, 4)
	for i := 1; i < len(words); i++ {
		if strings.ToLower(words[i]) != "as" {
			continue
		}
		at := i + 1
		for at < len(words) {
			lw := strings.ToLower(words[at])
			if lw != "not" && lw != "materialized" {
				break
			}
			at++
		}
		if at >= len(words) || words[at] != "(" {
			continue
		}
		nm := i - 1
		if words[nm] == ")" {
			for nm > 0 && words[nm] != "(" {
				nm--
			}
			if nm > 0 {
				nm--
			}
		}
		own[strings.ToLower(words[nm])] = struct{}{}
	}
	var opened []string
	named := make(map[string]struct{}, 8)
	var reads strings.Builder
	for i := 0; i < len(words); i++ {
		w := strings.ToLower(words[i])
		before := ""
		if i > 0 {
			before = strings.ToLower(words[i-1])
		}
		if w == "(" {
			opened = append(opened, before)
		} else if w == ")" {
			if len(opened) > 0 {
				opened = opened[:len(opened)-1]
			}
		} else if w == "from" || w == "join" || w == "into" || w == "update" {
			if w == "from" && (before == "distinct" || (len(opened) > 0 && takesFrom(opened[len(opened)-1]))) {
				continue
			}
			at := i + 1
			if at < len(words) {
				lw := strings.ToLower(words[at])
				if lw == "only" || lw == "lateral" {
					at++
				}
			}
			if at >= len(words) {
				continue
			}
			nm := words[at]
			low := strings.ToLower(nm)
			called := w != "into" && at+1 < len(words) && words[at+1] == "("
			c0 := nm[0]
			isNm := isAlpha(c0) || c0 == '_' || c0 == '"' || c0 >= 128
			_, isOwn := own[low]
			_, isNamed := named[nm]
			if called || !isNm || isReserved(low) || isOwn || isNamed {
				continue
			}
			one := strings.ToUpper(w) + " " + nm
			if reads.Len()+len(one) > namesMax {
				break
			}
			reads.WriteByte(' ')
			reads.WriteString(one)
			named[nm] = struct{}{}
		}
	}
	if reads.Len() == 0 {
		return titleMax
	}
	lim := titleMax - reads.Len() - 6
	if lim > len(sql) {
		lim = len(sql)
	}
	end := lim
	for end > 0 && end < len(sql) && sql[end] != ' ' {
		end--
	}
	return len(bytes.TrimSpace(sql[:end])) + 6 + reads.Len()
}

func benchSQL(path string) {
	data, err := os.ReadFile(path)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	totalBytes := uint64(len(data))
	t0 := time.Now()
	var queries uint64
	shapes := make(map[string]struct{}, 256)
	buf := make([]byte, 0, 1024)
	keyPrefix := []byte("bench/pg\nquery\n")
	keyBuf := make([]byte, 0, 800)
	titleSink := 0

	pos := 0
	n := len(data)
	for pos < n {
		nl := bytes.IndexByte(data[pos:], '\n')
		var end int
		if nl < 0 {
			end = n
		} else {
			end = pos + nl
		}
		if end > pos {
			queries++
			sc := scrubSQL(data[pos:end], buf)
			buf = sc[:0]
			ident := queryIdentity(sc)
			titleSink += queryTitleLen(sc)
			keyBuf = append(keyBuf[:0], keyPrefix...)
			keyBuf = append(keyBuf, ident...)
			fp := blake3Hex12(keyBuf)
			shapes[fp] = struct{}{}
		}
		pos = end + 1
	}
	if titleSink < 0 {
		fmt.Println(titleSink)
	}
	parseMs := float64(time.Since(t0).Nanoseconds()) / 1e6
	out := map[string]any{
		"engine":        "go1.24-re2",
		"queries":       queries,
		"bytes":         totalBytes,
		"unique_shapes": len(shapes),
		"parse_ms":      float64(int(parseMs*1000+0.5)) / 1000.0,
	}
	b, _ := json.Marshal(out)
	fmt.Println(string(b))
}

func main() {
	if len(os.Args) != 3 || (os.Args[1] != "--logs" && os.Args[1] != "--sql") {
		fmt.Fprintln(os.Stderr, "usage: go_bench --logs|--sql <file>")
		os.Exit(2)
	}
	if os.Args[1] == "--logs" {
		benchLogs(os.Args[2])
	} else {
		benchSQL(os.Args[2])
	}
}
