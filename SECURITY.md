# Security Policy

## Reporting a Vulnerability

Please report security issues privately via GitHub Security Advisories:
<https://github.com/tedin7/tardigrade/security/advisories/new>.

Never attach unredacted production access logs, database query dumps, SSH configs, or host IPs to public issues.

## Security Model

- `caps`: `[.Env, .Fs, .Stdio, .Process, .Clock]`.
- Strictly read-only SSH collection via `docker exec`; installs nothing on target hosts and never reads, prompts for, or stores DB passwords.
- SQL literals/comments, Redis key suffixes, MongoDB values, query strings, tokens, and PII-bearing path segments are redacted on the target host before data crosses SSH.
- HTML exports escape untrusted strings via `html_esc` to prevent XSS.
- Note that path redaction is heuristic for plain lowercase single-word names outside known `name_words`; extend `"name_words"` in config for sensitive domain segments.
