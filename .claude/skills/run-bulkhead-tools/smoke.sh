#!/usr/bin/env bash
# Usage: smoke.sh cli|kit|all   (run from anywhere)
#   cli  install boxcheck in a temp venv, run it for real, run the unit tests
#   kit  build the sandbox stack, prove containment, tear it down
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
TMP=$(mktemp -d)
CA=${PROXY_CA:-/root/.ccr/ca-bundle.crt}
cleanup() {
  if [ -f "$TMP/kit/o.yaml" ]; then
    (cd "$TMP/kit" && docker compose -p kitsmoke -f compose.yaml -f o.yaml down -v >/dev/null 2>&1) || true
  fi
  rm -rf "$TMP"
}
trap cleanup EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

cli() {
  python3 -m venv "$TMP/venv"
  "$TMP/venv/bin/pip" install -q --disable-pip-version-check -e "$ROOT/products/boxcheck[dev]"
  local bc="$TMP/venv/bin/boxcheck" rc=0
  "$bc" "$ROOT/products/boxcheck/tests/fixtures" >"$TMP/bad.txt" || rc=$?
  [ "$rc" = 1 ] || fail "bad fixtures should exit 1, got $rc"
  grep -q "grade F" "$TMP/bad.txt" || fail "bad fixtures should grade F"
  "$bc" "$ROOT/products/sandbox-kit" | tail -1
  "$TMP/venv/bin/pytest" -q -p no:cacheprovider "$ROOT/products/boxcheck" | tail -1
  node --test "$ROOT/site/calc-core.test.js" | grep -E "^# (pass|fail)"
  echo "OK: cli"
}

kit() {
  docker info >/dev/null 2>&1 || fail "docker daemon not running (see SKILL.md)"
  cp -r "$ROOT/products/sandbox-kit" "$TMP/kit"
  cd "$TMP/kit"
  local args=()
  # Behind a TLS-intercepting proxy, the build needs its CA. Patch the COPY only.
  if [ -f "$CA" ] && [ -n "${HTTPS_PROXY:-}" ]; then
    for d in . proxy; do
      cp "$CA" $d/ca.crt
      sed -i '/^FROM /a COPY ca.crt /etc/ssl/certs/ca-certificates.crt' $d/Dockerfile
    done
    args=(--network host --build-arg HTTPS_PROXY --build-arg "https_proxy=$HTTPS_PROXY" --build-arg "http_proxy=$HTTPS_PROXY")
  fi
  docker build -q "${args[@]}" -t kitsmoke-sandbox . >/dev/null
  docker build -q "${args[@]}" -t kitsmoke-proxy proxy >/dev/null
  cat > o.yaml <<'YAML'
services:
  sandbox: {image: kitsmoke-sandbox, command: ["sleep", "600"]}
  egress-proxy: {image: kitsmoke-proxy}
YAML
  local dc=(docker compose -p kitsmoke -f compose.yaml -f o.yaml)
  "${dc[@]}" up -d --no-build >/dev/null 2>&1
  sleep 5
  "${dc[@]}" exec -T sandbox python - <<'PY' || fail "containment checks"
import os, socket, sys, urllib.request as u

def error(fn):
    try:
        fn()
    except Exception as e:
        return str(e)
    return ""

status = u.urlopen("https://pypi.org", timeout=20).status
flags = dict(l.split(":\t") for l in open("/proc/self/status").read().splitlines() if ":\t" in l)
checks = {
    "allowlisted domain reachable": status == 200,
    "other domain denied by proxy": "403" in error(lambda: u.urlopen("https://example.com", timeout=20)),
    "no route around the proxy": "unreachable" in error(lambda: socket.create_connection(("1.1.1.1", 443), timeout=3)),
    "unprivileged user": os.getuid() == 10001,
    "read-only root filesystem": "Read-only" in error(lambda: open("/x", "w")),
    "no capabilities": int(flags["CapEff"], 16) == 0,
    "no-new-privileges": flags["NoNewPrivs"].strip() == "1",
}
for name, ok in checks.items():
    print("PASS" if ok else "FAIL", name)
sys.exit(0 if all(checks.values()) else 1)
PY
  echo "OK: kit"
}

case "${1:-all}" in
  cli) cli ;;
  kit) kit ;;
  all) cli; kit ;;
  *) echo "usage: $0 cli|kit|all" >&2; exit 2 ;;
esac
