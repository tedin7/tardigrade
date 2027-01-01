# Join `tardigrade` (Humans & Coding Agents)

Welcome! `tardigrade` is an open-source, read-only SSH slow-query and HTTP p95 observer written in pure Blood (`tedin7/tardigrade`, MIT licensed).

## One-Line Prompt for a Coding Agent

Paste this into Claude Code, Antigravity, Codex, OpenCode, or any coding agent:

```text
Clone https://github.com/tedin7/tardigrade, read JOIN.md, docs/ROADMAP.md, llms.txt, and CONTRIBUTING.md, pick one open `good first issue` or `help wanted` issue, implement a minimal well-tested fix preserving read-only SSH and PII redaction invariants, run the exact Blood 0.0.28 checks from JOIN.md, and open a PR explaining what you verified.
```

## Verify Locally (Blood `0.0.28`)

```sh
blood check --all-errors
blood lint
BLOOD_NO_VERDICT_CACHE=1 blood test
```

For fast inner-loop iteration while editing, use `blood test --dev`. Run the full command list above before opening your PR.

## Constraints to Respect

- **Package target:** `.` (`tardigrade`, entry `tardigrade.main`)
- **Capabilities:** `[.Env, .Fs, .Stdio, .Process, .Clock]` — do not add new capabilities without explicit discussion.
- **Privacy & safety:** strictly read-only SSH scripts; zero password storage; keep PII/literal redaction on-host before wire output.
- **Output compatibility:** preserve existing Italian JSON keys (`fonti`, `voci`, `correlazioni`, `stato`).
- **Keep diffs minimal:** one issue per PR, zero unrelated refactors, zero real host IPs/configs/secrets.

## Where to Start

- Open issues: <https://github.com/tedin7/tardigrade/issues>
- Roadmap: [`docs/ROADMAP.md`](docs/ROADMAP.md)
- Contributing guide: [`CONTRIBUTING.md`](CONTRIBUTING.md)
- Machine-readable overview: [`llms.txt`](llms.txt)
- Discussions: <https://github.com/tedin7/tardigrade/discussions>
