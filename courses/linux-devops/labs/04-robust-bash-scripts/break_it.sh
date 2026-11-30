#!/usr/bin/env bash
# break_it.sh: three ways strict mode surprises you.
#
# Each case runs a tiny script under "set -euo pipefail" in a child bash,
# prints the script, its output and its exit status.
#
# Usage:
#   ./break_it.sh 1   # grep finds nothing, pipefail stops the script silently
#   ./break_it.sh 2   # "local v=$(cmd)" hides the failure of cmd
#   ./break_it.sh 3   # set -e is switched off inside "if f" and "f || ..."
set -euo pipefail

self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# demo TITLE SCRIPT: run SCRIPT with strict mode in a child bash inside $work.
demo() {
  printf -- '--- %s\n' "$1"
  sed 's/^/  > /' <<< "$2"
  set +e
  out=$(cd "$work" && bash -c "set -euo pipefail
$2" 2>&1)
  local rc=$?
  set -e
  if [[ -n $out ]]; then sed 's/^/  | /' <<< "$out"; else echo "  | (no output)"; fi
  printf '  exit status: %d\n\n' "$rc"
}

case "${1:-}" in
  1)
    printf 'INFO start\nINFO ok\n' > "$work/clean.log"
    demo "count ERROR lines in a log that has none" \
'n=$(cat clean.log | grep ERROR | wc -l)
echo "errors: $n"'
    demo "fixed: grep exit 1 means no match, which is fine here" \
'n=$(cat clean.log | { grep ERROR || [[ $? -eq 1 ]]; } | wc -l)
echo "errors: $n"'
    ;;
  2)
    demo "local and the command substitution on one line" \
'f() {
  local v=$(cat missing.conf)
  echo "still running, v=\"$v\""
}
f
echo "script finished"'
    demo "fixed: declare first, assign on its own line" \
'f() {
  local v
  v=$(cat missing.conf)
  echo "still running, v=\"$v\""
}
f
echo "script finished"'
    ;;
  3)
    demo "a function that fails half-way, called from if" \
'deploy() {
  false                       # pretend the upload failed
  echo "  deploy: marking release as live"
}
if deploy; then echo "deploy succeeded"; fi'
    demo "the same function called on its own line" \
'deploy() {
  false
  echo "  deploy: marking release as live"
}
deploy
echo "deploy succeeded"'
    ;;
  *)
    sed -n '2,10p' "$self" | sed 's/^# \{0,1\}//'
    exit 2
    ;;
esac
