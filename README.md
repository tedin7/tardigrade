# tardigrade

Finds the slow queries and slow pages of your sites before they become errors. Written in [Blood](https://github.com/anomalyco/blood).

One run reads every host at once over ssh, **read only**, and writes one JSON file that a dashboard can show. Run it from a timer every 10 minutes. It installs nothing on the hosts.

This is an independent project, not part of Blood. It was written with AI assistance.

## What it reads

| Source (`kind`) | How | What you get |
|---|---|---|
| `postgres` | `pg_stat_statements` differences between two runs, `pg_stat_activity`, `pg_stat_user_tables` | slow queries, connections near the maximum, stale statistics |
| `clickhouse` | `system.query_log` of the window | slow queries |
| `mongo` | "Slow query" lines of `docker logs` | shapes of slow operations |
| `redis` | `SLOWLOG GET` | slow commands, with key patterns |
| `pagine` | access logs that record a request time (text with `rt=`, `duration=` or `urt=`, or JSON with `request_time`) | p95, mean and worst per route |

Databases are containers reached with `docker exec`, with the logins the container already has. No password is read, typed or stored: a server that asks for one is left alone and said so in a note. Mongo connections are asked only with `"connections": true`, for a server that answers without a login.

A missing table or extension is checked before it is queried, so a run does not leave errors in the server's own logs.

## Use

```sh
blood build --release tardigrade.main -o tardigrade
./tardigrade --config config.json                 # writes the files named in the config
./tardigrade --config config.json --show web-1    # prints the script for web-1 and runs nothing
```

See `config.example.json`. `ssh` is an alias of your ssh config (default: the host `name`), or `local`. Exit status: 0 done (even if some source was not read, or another run is still going), 1 a file could not be read or written, 2 bad arguments.

Runs that share a state file never overlap: the second one says so and exits 0. A lock left by a killed run expires after 2 minutes.

Capabilities: `Env`, `Fs`, `Stdio`, `Process`, `Clock`. On the hosts it needs a shell, `docker`, `awk` and `gzip`.

## The output

Keys and messages are in Italian. `fonti` lists every source with `ok`, `errore` or `nota`. `voci` lists what is slow: every `critico` and `attenzione`, plus the 5 `ok` that took most time in each source, 400 at most. A missing value is `null`, never 0.

Titles have fixed forms, so a page can rely on them:

| What | `titolo` |
|---|---|
| query | the SQL with `?` for values, 400 characters at most; a longer one keeps its beginning, then `(...) FROM a JOIN b` with the tables it reads |
| mongo | `db.collection op {fields}`, then `[plan]` when mongo logs it; `{fields}` is absent when the command filters on nothing |
| page | `/route/{x}`, one placeholder for numbers, codes and names; `/categoria NAME` for a log that records categories |
| stale statistics | `Statistiche vecchie: schema.table` |
| connections | `Connessioni al database` |

`solo_lente: true` marks entries from a slow log (mongo, redis): `chiamate`, `media_ms` and `totale_s` count only the operations the server logged as slow, and `quota_pct` is `null`.

`prima_ms`, `volte` and `andamento` compare the mean for queries and the p95 for pages. `prima_ms` stays `null` until 24 hours have been measured. `dal` is since when the entry has had its present `stato`.

A source that could not be read in full (a command that failed or ran out of time, an SQL error) has `ok: false` and nothing about it moves: the next run reads the same window again. A `nota` says when only part was read. The report is written before the state.

The state file stays under about 2 MB: 900 causes with a week of hourly means, and 1,500 queries of counters per database besides those with a text.

## Thresholds

All in `src/judge.blood`; any of them can be set under `thresholds` in the config.

| | attenzione | critico |
|---|---|---|
| query | mean >= 1 s with >= 5 calls, or >= 2x usual, mean >= 200 ms and >= 5 calls | mean >= 5 s with >= 5 calls, or >= 4x usual, mean >= 1 s, >= 10% of the time and >= 5 calls |
| mongo | >= 5 slow in the window, mean >= 100 ms | >= 20 slow, mean >= 5 s |
| redis | >= 5 slow with mean >= 1 s, or >= 50 slow | >= 20 slow, mean >= 5 s |
| page | p95 >= 2 s with >= 20 requests | p95 >= 5 s with >= 50 requests, or >= 4x usual, p95 >= 2 s and >= 20 requests |
| connections | >= 70% of the maximum | >= 85% |
| statistics | table >= 50,000 rows with > 20% changed | never |

## Privacy

Nothing that names a person is written. Query texts lose literals and comments. Redis keys keep the word before the first `:`; a key without one is `{x}`. Mongo gives field names, not values. Paths lose the query string on the host itself; numbers, codes, long random words, what follows a word about people or secrets (`users`, `utenti`, `benutzer`, `reset`, `token`, `verify`, `invite`, `share` and more), and places with many different words become `{x}`; add your own words with `"name_words": ["..."]`; a route asked fewer than 5 times is never written.

This is a heuristic for paths: a name written as one plain lowercase word, in a place with few different words and not after a word like `player` or `user`, would stay. Right after the language or the API version a site keeps up to 40 section names; deeper, up to 8.

A table is as large as the bigger of the rows PostgreSQL's counters have seen and the rows its planner knows: a restart zeroes the first, not the second. It is "never analyzed" only when the planner has no statistics for it, whatever the dates say.

A log that is copied aside and emptied (`copytruncate`) is finished from its `.1` copy. One that is renamed and compressed at once loses the lines written since the last run: the source then says it was read in part.

## Limits

- The first run reports no PostgreSQL query: there is nothing to subtract from yet.
- A query outside the 200 heaviest and 100 slowest has no text; it is shown by its `queryid`.
- Only `SELECT`, `INSERT`, `UPDATE`, `DELETE`, `WITH` and `MERGE` count: `VACUUM`, `ANALYZE`, `CREATE INDEX`, `COPY` (pg_dump) and monitoring queries do not. Other night jobs can be left out with `ignore`.
- Requests of bots are not counted when the log tells them apart (`keep_bots` counts them).
- At most 60,000 log lines per source and run; a note says when part of a window was left out.
- A query that was not among the kept counters is measured from the run after it enters them.
- A host that does not answer in 25 s is marked not read.
