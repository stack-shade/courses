#!/usr/bin/env bash
# signals.sh: start small process trees, send them signals and watch what
# happens to parents and children.
#
# Usage:
#   ./signals.sh 1   # TERM a parent that traps it: its children are orphaned
#   ./signals.sh 2   # TERM a parent that forwards the signal to its children
#   ./signals.sh 3   # signal a whole process group with kill -- -PGID
#   ./signals.sh 4   # KILL cannot be trapped; exit codes are 128 + signal
#   ./signals.sh 5   # (break it) why a background job ignores Ctrl-C
#   ./signals.sh all # run 1 to 4
#
# Every process this script starts is tracked and killed on exit, so nothing
# is left running. Each scenario takes about 1 to 2 seconds.
set -euo pipefail

self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
work=$(mktemp -d)
pidfile="$work/pids"
: > "$pidfile"

cleanup() {
  # Kill anything we started that is still alive, then remove the work dir.
  local p
  while read -r p; do
    kill -KILL "$p" 2>/dev/null || true
  done < "$pidfile"
  rm -rf "$work"
}
trap cleanup EXIT

# Print a small table for the given PIDs (skips PIDs that no longer exist).
show() {
  local label=$1; shift
  echo "  $label"
  ps -o pid=,ppid=,pgid=,stat=,comm= -p "$(IFS=,; echo "$*")" 2>/dev/null \
    | awk '{printf "    pid=%-7s ppid=%-7s pgid=%-7s stat=%-5s", $1, $2, $3, $4;
            $1=$2=$3=$4=""; sub(/^ +/, ""); print " " $0}' \
    || echo "    (none of these processes exist)"
}

# A "service": a bash process with 2 child workers (sleep 20).
# $1 = what to do on SIGTERM: "trap" (clean up, exit 0) or "forward".
start_service() {
  local mode=$1
  bash -c '
    mode=$1; pidfile=$2
    sleep 20 & echo $! >> "$pidfile"
    sleep 20 & echo $! >> "$pidfile"
    if [[ $mode == forward ]]; then
      trap "echo \"    [service $$] got TERM, forwarding to children\"; kill -TERM \$(jobs -p); wait; exit 0" TERM
    else
      trap "echo \"    [service $$] got TERM, cleaning up and exiting\"; exit 0" TERM
    fi
    wait
  ' service "$mode" "$pidfile" &
  svc=$!
  echo "$svc" >> "$pidfile"
  sleep 0.3                               # give it time to start its children
  kids=$(pgrep -P "$svc" | paste -sd, -)
}

scenario1() {
  echo "== 1. Parent traps TERM and exits; children keep running"
  start_service trap
  show "before: service $svc and its children" "$svc" "$kids"
  kill -TERM "$svc"
  { wait "$svc"; } 2>/dev/null && rc=$? || rc=$?
  echo "  service exit status: $rc"
  sleep 0.2
  show "after: the children are still alive, with a new parent (ppid)" "$kids"
  local newppid
  newppid=$(ps -o ppid= -p "${kids%%,*}" 2>/dev/null | tr -d ' ' || true)
  if [[ -n $newppid ]]; then
    printf '  pid %s, which adopted them, is: %s\n' "$newppid" "$(ps -o args= -p "$newppid" | cut -c1-60)"
  fi
}

scenario2() {
  echo "== 2. Parent forwards TERM to its children before exiting"
  start_service forward
  show "before" "$svc" "$kids"
  kill -TERM "$svc"
  { wait "$svc"; } 2>/dev/null && rc=$? || rc=$?
  echo "  service exit status: $rc"
  sleep 0.2
  show "after" "$svc" "$kids"
}

scenario3() {
  echo "== 3. Signal the whole process group at once"
  set -m                                   # job control: each job gets its own group
  start_service trap
  set +m
  local pgid
  pgid=$(ps -o pgid= -p "$svc" | tr -d ' ')
  show "before: all three share pgid $pgid" "$svc" "$kids"
  echo "  \$ kill -TERM -- -$pgid"
  kill -TERM -- "-$pgid"
  { wait "$svc"; } 2>/dev/null && rc=$? || rc=$?
  echo "  service exit status: $rc"
  sleep 0.2
  show "after" "$svc" "$kids"
}

scenario4() {
  echo "== 4. KILL cannot be trapped; exit status is 128 + signal number"
  local sig rc p
  for sig in TERM HUP KILL; do
    bash -c 'trap "echo \"    [pid $$] trapped $1, exiting 0\"; exit 0" TERM HUP
             sleep 20 & echo $! >> "$2"; wait' child "$sig" "$pidfile" &
    p=$!
    echo "$p" >> "$pidfile"
    sleep 0.2
    kill -s "$sig" "$p"
    { wait "$p"; } 2>/dev/null && rc=$? || rc=$?
    printf '  sent %-4s (signal %2d) to a trapping shell -> exit status %3d\n' "$sig" "$(kill -l "$sig")" "$rc"
  done
  sleep 20 &
  p=$!
  echo "$p" >> "$pidfile"
  sleep 0.2
  kill -TERM "$p"
  { wait "$p"; } 2>/dev/null && rc=$? || rc=$?
  printf '  sent TERM (signal 15) to plain sleep      -> exit status %3d\n' "$rc"
}

scenario5() {
  echo "== 5. Background jobs in a script ignore INT (Ctrl-C)"
  local p rc start m
  for m in off on; do
    [[ $m == on ]] && set -m
    bash -c 'trap "echo \"    [pid $$] trapped INT\"; exit 0" INT
             sleep 2 & echo $! >> "$1"; wait' child "$pidfile" &
    p=$!
    [[ $m == on ]] && set +m
    echo "$p" >> "$pidfile"
    sleep 0.2
    start=$(date +%s%N)
    kill -INT "$p"
    { wait "$p"; } 2>/dev/null && rc=$? || rc=$?
    printf '  job control %-3s: INT sent, process exited %4d ms later, status %d\n' \
      "$m" "$(( ($(date +%s%N) - start) / 1000000 ))" "$rc"
  done
}

case "${1:-}" in
  1) scenario1 ;;
  2) scenario2 ;;
  3) scenario3 ;;
  4) scenario4 ;;
  5) scenario5 ;;
  all) scenario1; echo; scenario2; echo; scenario3; echo; scenario4 ;;
  *) sed -n '2,14p' "$self" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
