#!/usr/bin/env bash
# break_it.sh: three common permission mistakes, each in its own temporary
# directory that is removed on exit.
#
# Usage:
#   ./break_it.sh 1   # a directory you cannot delete, even though you own it
#   ./break_it.sh 2   # chmod -R 644 locks you out of a directory tree
#   ./break_it.sh 3   # umask 000 creates files anyone can change
set -euo pipefail

self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
work=$(mktemp -d)
cleanup() { find "$work" -type d -exec chmod u+rwx {} \; 2>/dev/null || true; rm -rf "$work"; }
trap cleanup EXIT
cd "$work"

mode_of() { stat -c '%A %a' "$1" 2>/dev/null || stat -f '%Sp %Lp' "$1"; }

# show CMD: print the command, run it, print its exit status. Never stops the script.
show() {
  printf '$ %s\n' "$1"
  set +e
  ( eval "$1" ) 2>&1 | sed 's/^/  /'
  local rc=${PIPESTATUS[0]}
  set -e
  printf '  (exit status %d)\n' "$rc"
}

case "${1:-}" in
  1)
    echo "== 1. You own it, but you cannot delete it"
    mkdir -p build/cache && touch build/cache/a.o build/cache/b.o
    show "chmod 555 build/cache"
    show "rm -rf build"
    show "ls build/cache"
    echo "Deleting a.o changes the directory build/cache, and it has no w bit."
    show "chmod u+w build/cache && rm -rf build && echo removed"
    ;;
  2)
    echo "== 2. chmod -R 644 removes x from directories"
    mkdir -p site/css && echo 'body{}' > site/css/main.css && echo '<h1>hi</h1>' > site/index.html
    show "chmod -R 644 site"
    show "cat site/css/main.css"
    show "ls -l site"
    echo "chmod changed site first, then could not enter it to change the rest."
    echo "Fix: capital X adds x only to directories (and files already executable)."
    show "chmod u+x site && chmod -R u=rwX,go=rX site"
    show "cat site/css/main.css"
    printf '  site/css now: %s   site/index.html now: %s\n' "$(mode_of site/css)" "$(mode_of site/index.html)"
    ;;
  3)
    echo "== 3. umask 000: every new file is writable by everyone"
    show "(umask 000; echo 'API_KEY=example' > secrets.env)"
    printf '  secrets.env: %s\n' "$(mode_of secrets.env)"
    show "(umask 077; echo 'API_KEY=example' > secrets2.env)"
    printf '  secrets2.env: %s\n' "$(mode_of secrets2.env)"
    echo "umask only removes bits. A new file starts at 666 and a directory at 777,"
    echo "so umask 000 leaves both open to every user on the machine."
    ;;
  *)
    sed -n '2,8p' "$self" | sed 's/^# \{0,1\}//'
    exit 2
    ;;
esac
