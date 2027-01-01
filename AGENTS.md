# Agent Instructions

## Software Craft

Software is art. There is beauty and elegance in code.

## Working in `tardigrade`

- Entry point: `tardigrade.main`; capabilities: `[.Env, .Fs, .Stdio, .Process, .Clock]`.
- Preserve read-only SSH collection (never mutate remote state, never read/store DB passwords) and keep PII redaction on the target host before output leaves SSH.
- Preserve existing Italian output JSON keys (`fonti`, `voci`, `correlazioni`, `stato`) for dashboard compatibility.
- Before opening a PR, read `JOIN.md`, `docs/ROADMAP.md`, and `llms.txt`, and run:
  ```sh
  blood check --all-errors
  blood lint
  BLOOD_NO_VERDICT_CACHE=1 blood test
  ```
- Inspect exports with `blood map --sig`. Keep diffs minimal and never commit host configs, IPs, or secrets.
