#!/usr/bin/env bash
# questions.sh: save the generated log to a temporary file and answer six
# questions about it, printing each pipeline before its answer.
#
# Everything happens inside a mktemp -d directory that is removed on exit.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

log="$work/access.log"
"$here/make_log.sh" > "$log"

# ask "question" "pipeline": print both, then run the pipeline on the log.
# The inner bash runs WITHOUT pipefail on purpose: in "sort | head -3", head
# exits early, sort gets SIGPIPE (exit 141), and pipefail would report that
# harmless early exit as a failure.
ask() {
  printf '\n== %s\n$ %s\n' "$1" "$2"
  (cd "$work" && bash -c "$2")
}

printf 'log: %s (%s lines, %s bytes)\n' "access.log" "$(wc -l < "$log" | tr -d ' ')" "$(wc -c < "$log" | tr -d ' ')"

ask "1. Which status codes appear, and how often?" \
    "awk '{print \$9}' access.log | sort | uniq -c | sort -rn"

ask "2. Which 3 clients send the most requests?" \
    "awk '{print \$1}' access.log | sort | uniq -c | sort -rn | head -3"

ask "3. Who is getting 401 Unauthorized, and on which path?" \
    "awk '\$9 == 401 {print \$1, \$7}' access.log | sort | uniq -c"

ask "4. When did the 500 errors happen (per minute)?" \
    "grep '\" 500 ' access.log | awk '{print substr(\$4, 14, 5)}' | uniq -c"

ask "5. Which paths are slowest on average (ms)?" \
    "awk '{s[\$7] += \$NF; n[\$7]++} END {for (p in s) printf \"%7.1f %5d  %s\\n\", s[p]/n[p], n[p], p}' access.log | sort -rn | head -3"

ask "6. What are the 3 slowest single requests?" \
    "awk '{print \$NF, \$4, \$7, \$9}' access.log | sort -rn | head -3"

printf '\n(temporary directory %s removed on exit)\n' "$work"
