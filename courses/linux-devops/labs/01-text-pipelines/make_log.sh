#!/usr/bin/env bash
# make_log.sh: print a synthetic web server access log to stdout.
#
# The log is deterministic: the same --seed always gives the same lines,
# on any machine, because it uses its own small random number generator
# instead of $RANDOM. Nothing is written to disk.
#
# Usage:
#   ./make_log.sh                 # 2,000 lines, combined log format + latency
#   ./make_log.sh --json          # the same requests as JSON lines
#   ./make_log.sh --lines 500 --seed 7
set -euo pipefail

lines=2000
seed=42
format=text

while (( $# > 0 )); do
  case "$1" in
    --lines) lines="$2"; shift 2 ;;
    --seed)  seed="$2";  shift 2 ;;
    --json)  format=json; shift ;;
    -h|--help)
      sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'
      exit 0 ;;
    *) echo "make_log.sh: unknown option: $1" >&2; exit 2 ;;
  esac
done

# Linear congruential generator (same constants as many C libraries).
# rng N sets the global variable r to a number in 0..N-1.
state=$seed
r=0
rng() {
  state=$(( (state * 1103515245 + 12345) % 2147483648 ))
  r=$(( (state / 65536) % $1 ))
}

# 30 normal clients in documentation address ranges (RFC 5737).
ips=()
for i in $(seq 1 15); do ips+=("198.51.100.$((i * 7))"); done
for i in $(seq 1 15); do ips+=("192.0.2.$((i * 11))"); done
attacker="203.0.113.7"

agents=("Mozilla/5.0 (X11; Linux x86_64)" "Mozilla/5.0 (Macintosh)" "curl/8.5.0" "Mozilla/5.0 (iPhone)")
pages=("/" "/products" "/products/17" "/products/42" "/products/99" "/cart" "/api/search?q=shoes" "/api/search?q=hat" "/static/app.js" "/static/style.css")

t=36000          # seconds since midnight: start at 10:00:00
for (( n = 0; n < lines; n++ )); do
  rng 3; t=$(( t + r ))
  hh=$(( t / 3600 )); mm=$(( t % 3600 / 60 )); ss=$(( t % 60 ))
  printf -v ts '02/Nov/2026:%02d:%02d:%02d +0000' "$hh" "$mm" "$ss"

  method=GET; status=200
  rng 100; kind=$r
  if (( kind < 8 )); then
    # A password-guessing client: many failed POSTs to /login.
    ip=$attacker; method=POST; path=/login; status=401; agent="python-requests/2.31"
    rng 40; ms=$(( 20 + r )); bytes=19
  else
    rng ${#ips[@]}; ip=${ips[$r]}
    rng ${#agents[@]}; agent=${agents[$r]}
    rng 100
    if (( r < 3 )); then
      path=/wp-admin/install.php; status=404; bytes=153; ms=2
    elif (( r < 6 )); then
      path=/login; method=POST; status=302; bytes=0; rng 60; ms=$(( 40 + r ))
    else
      rng ${#pages[@]}; path=${pages[$r]}
      rng 5000; bytes=$(( 800 + r ))
      rng 80; ms=$(( 5 + r ))
      if [[ $path == /api/search* ]]; then
        rng 400; ms=$(( 60 + r ))
        # Between 10:20 and 10:25 the search backend is failing.
        if (( t >= 37200 && t < 37500 )); then
          rng 100
          if (( r < 60 )); then status=500; bytes=21; ms=$(( 2000 + r * 10 )); fi
        fi
      elif [[ $path == /static/* ]]; then
        ms=1
        rng 100; if (( r < 30 )); then status=304; bytes=0; fi
      fi
    fi
  fi

  if [[ $format == json ]]; then
    printf '{"ip":"%s","time":"2026-11-02T%02d:%02d:%02dZ","method":"%s","path":"%s","status":%d,"bytes":%d,"ms":%d,"agent":"%s"}\n' \
      "$ip" "$hh" "$mm" "$ss" "$method" "$path" "$status" "$bytes" "$ms" "$agent"
  else
    printf '%s - - [%s] "%s %s HTTP/1.1" %d %d "-" "%s" %d\n' \
      "$ip" "$ts" "$method" "$path" "$status" "$bytes" "$agent" "$ms"
  fi
done
