#!/usr/bin/env bash
# fragile.sh SRC DEST: back up SRC/*.log into DEST, count ERROR lines,
# and delete SRC/*.tmp scratch files.
#
# THIS SCRIPT IS BROKEN ON PURPOSE. It has no strict mode, no quoting and no
# checks, so you can watch it fail in lab.sh. Do not copy it.
#
# Safety guard (not part of the lesson): it only runs inside the sandbox that
# lab.sh creates, because a failed "cd" would make it delete *.tmp files in
# whatever directory you ran it from.
if [[ -z "${LAB_SANDBOX:-}" || "$PWD" != "$LAB_SANDBOX" ]]; then
  echo "fragile.sh: run it through ./lab.sh, not directly" >&2
  exit 64
fi

src=$1
dest=$2

cd $src
errors=$(cat *.log | grep ERROR | wc -l)
for f in $(ls *.log); do
  cp $f $dest/$f.bak
done
rm -f *.tmp
echo "backed up $(ls $dest | wc -l) files, $errors error lines"
