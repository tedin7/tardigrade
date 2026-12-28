#!/bin/sh
# Behaviour test against a real PostgreSQL: a snapshot exporter that waits for its readers is not reported
# as a transaction left open, while another idle transaction still is.
# Usage: tests/snapshot_exporter.sh PATH_TO_TARDIGRADE   (needs podman, takes about 70 s)
set -eu

bin=$(realpath "$1")
work=$(mktemp -d)
box=tardigrade-test-$$
trap 'podman rm -f -t 0 "$box" >/dev/null 2>&1; find "$work" -depth -delete' EXIT

# The sensor talks to `docker`: here it is podman.
printf '#!/bin/sh\nexec podman "$@"\n' > "$work/docker"
chmod +x "$work/docker"
cat > "$work/config.json" <<EOF
{"output": "$work/report.json", "state": "$work/state.json", "hosts": [
  {"name": "here", "ssh": "local", "sources": [{"kind": "postgres", "site": "test", "container": "$box"}]}]}
EOF

podman run --rm -d --name "$box" -e POSTGRES_PASSWORD=test docker.io/library/postgres:17-alpine >/dev/null
# Over TCP: the server the image starts to initialise itself answers on the socket only.
until podman exec "$box" pg_isready -q -h 127.0.0.1 -U postgres; do sleep 1; done

session() {
  { printf '%s\n' "$1"; sleep 120; } | podman exec -i "$box" psql -q -U postgres >/dev/null 2>&1 &
}
# Fails unless the report says exactly $1 about idle transactions ("" for nothing).
expect() {
  PATH="$work:$PATH" "$bin" --config "$work/config.json" >/dev/null
  got=$(grep -o '[0-9]* sessioni idle in transaction' "$work/report.json" || true)
  [ "$got" = "$1" ] || { echo "FAIL: expected '$1', got '$got'"; exit 1; }
}

session 'BEGIN ISOLATION LEVEL REPEATABLE READ; SELECT pg_export_snapshot();'
sleep 62
expect ""
session 'BEGIN; SELECT 1;'
sleep 62
expect "1 sessioni idle in transaction"
echo PASS
