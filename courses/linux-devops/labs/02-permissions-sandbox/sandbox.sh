#!/usr/bin/env bash
# sandbox.sh: permission experiments inside a throwaway directory.
#
# Every experiment sets a mode on a file or directory that this script just
# created, tries one action as you (no sudo), and prints whether the kernel
# allowed it. Run with --quiz first to see the questions without answers.
#
# Usage:
#   ./sandbox.sh            # run all experiments and show results
#   ./sandbox.sh --quiz     # print the experiments only, so you can predict
#   ./sandbox.sh --keep     # keep the sandbox directory and print its path
set -euo pipefail

quiz=0
keep=0
for arg in "$@"; do
  case "$arg" in
    --quiz) quiz=1 ;;
    --keep) keep=1 ;;
    -h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "sandbox.sh: unknown option: $arg" >&2; exit 2 ;;
  esac
done

if (( EUID == 0 )); then
  echo "sandbox.sh: you are root. root bypasses read and write checks, so the" >&2
  echo "results would be wrong. Run this lab as a normal user." >&2
  exit 1
fi

work=$(mktemp -d)
cleanup() {
  # Give every directory back rwx so rm can delete what is inside it.
  find "$work" -type d -exec chmod u+rwx {} \; 2>/dev/null || true
  if (( keep )); then echo "kept: $work"; else rm -rf "$work"; fi
}
trap cleanup EXIT
cd "$work"

# Print a mode as "-rw-r--r-- 644" on Linux (GNU stat) or macOS (BSD stat).
mode_of() {
  stat -c '%A %a' "$1" 2>/dev/null || stat -f '%Sp %Lp' "$1"
}

n=0
# try "description" "setup commands" "action command"
# Runs setup, then action in a subshell, and reports allowed or denied.
try() {
  local what=$1 setup=$2 action=$3 out rc
  n=$(( n + 1 ))
  eval "$setup"
  if (( quiz )); then
    printf '%2d. %-44s %s\n' "$n" "$what" "allowed or denied?"
    return
  fi
  set +e
  out=$( (eval "$action") 2>&1 )
  rc=$?
  set -e
  if (( rc == 0 )); then result="allowed"; else result="DENIED"; fi
  out=${out%%$'\n'*}                       # keep the first line only
  if [[ $out =~ line\ [0-9]+:\ (.*)$ ]]; then  # drop "./sandbox.sh: line 57: "
    out=${BASH_REMATCH[1]}
  fi
  printf '%2d. %-44s %-8s %s\n' "$n" "$what" "$result" "${out:0:48}"
}

echo "sandbox: $work   user: $(id -un)   uid: $(id -u)"
echo
echo "== Files (you are the owner)"
printf 'hello\n' > f.txt
try "read a 644 file"                 "chmod 644 f.txt" "cat f.txt"
try "append to a 644 file"            "chmod 644 f.txt" "echo more >> f.txt"
try "append to a 444 file"            "chmod 444 f.txt" "echo more >> f.txt"
try "read a 000 file"                 "chmod 000 f.txt" "cat f.txt"
try "chmod a 000 file back to 600"    "chmod 000 f.txt" "chmod 600 f.txt && cat f.txt"

printf '#!/bin/sh\necho script ran\n' > run.sh
try "./run.sh when mode is 644"       "chmod 644 run.sh" "./run.sh"
try "sh run.sh when mode is 644"      "chmod 644 run.sh" "sh run.sh"
try "./run.sh when mode is 755"       "chmod 755 run.sh" "./run.sh"

echo
echo "== Directories"
mkdir d && printf 'inside\n' > d/known.txt
try "list a 700 directory"            "chmod 700 d" "ls d"
try "list a 300 directory (-wx)"      "chmod 300 d" "ls d"
try "read d/known.txt when d is 300"  "chmod 300 d" "cat d/known.txt"
try "create d/new.txt when d is 500"  "chmod 500 d" "touch d/new.txt"
try "list a 600 directory (rw-)"      "chmod 600 d" "ls d"
try "read d/known.txt when d is 600"  "chmod 600 d" "cat d/known.txt"
try "delete a 444 file in a 700 dir"  "chmod 700 d; chmod 444 d/known.txt" "rm -f d/known.txt && echo deleted"

echo
echo "== umask: the bits removed from new files (666) and directories (777)"
for mask in 022 002 077 027; do
  if (( quiz )); then
    printf '    umask %s: new file = ?   new directory = ?\n' "$mask"
    continue
  fi
  (
    umask "$mask"
    touch "file-$mask"
    mkdir "dir-$mask"
  )
  printf '    umask %s: new file = %-14s new directory = %s\n' \
    "$mask" "$(mode_of "file-$mask")" "$(mode_of "dir-$mask")"
done
