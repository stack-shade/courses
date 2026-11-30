#!/usr/bin/env bash
# robust.sh SRC DEST: back up SRC/*.log into DEST, count ERROR lines,
# and delete SRC/*.tmp scratch files.
#
# The same job as fragile.sh, written defensively:
#   - strict mode: stop on errors, unset variables and failed pipeline stages
#   - every expansion quoted, so names with spaces stay one word
#   - globs instead of parsing ls, with nullglob so "no match" means empty
#   - "--" before file names, so a file called "-n.log" is not an option
#   - arguments checked before anything is changed
#   - copies go to a staging directory first and are moved in at the end;
#     a trap removes the staging directory if anything fails
set -euo pipefail
shopt -s nullglob

die() { echo "robust.sh: $*" >&2; exit 1; }

(( $# == 2 )) || die "usage: robust.sh SRC DEST"
src=$1
dest=$2
[[ -d $src ]] || die "source directory not found: '$src'"

mkdir -p -- "$dest"
dest=$(cd -- "$dest" && pwd)              # absolute, so the cd below cannot change it
staging=$(mktemp -d "$dest/.staging.XXXXXX")
trap 'rm -rf -- "$staging"' EXIT

cd -- "$src"
logs=( *.log )
(( ${#logs[@]} > 0 )) || die "no .log files in '$src'"

# grep exits 1 when nothing matches. That is not an error here, but exit 2 is.
errors=$(cat -- "${logs[@]}" | { grep ERROR || [[ $? -eq 1 ]]; } | wc -l)

for f in "${logs[@]}"; do
  cp -- "$f" "$staging/$f.bak"
done
mv -- "$staging"/* "$dest"/
rm -f -- *.tmp

echo "backed up ${#logs[@]} files, $((errors)) error lines"
