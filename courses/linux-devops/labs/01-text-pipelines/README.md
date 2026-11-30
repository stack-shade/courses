---
title: "Text pipelines on real logs"
slug: "01-text-pipelines"
number: 1
afterLesson: "03-text-processing"
summary: "Generate a web server access log and answer real questions about it with grep, awk, sort, uniq, cut and jq, then see three ways a pipeline gives a wrong answer without any error."
estimatedMinutes: 30
status: "review"
---

## Goal

Most of the time, a production question starts as a text question: which client is hammering us, when did the errors start, which endpoint is slow? You can answer most of them in seconds with small tools joined by pipes. In this lab you will:

- generate a 2,000-line web server access log that has a few problems hidden in it;
- answer questions with `awk`, `sort`, `uniq -c`, `grep`, `cut` and `head`;
- query the same data as JSON lines with `jq`;
- see three pipelines that run without error and still give the wrong answer.

This lab goes with [Text processing](../../lessons/03-text-processing/index.md).

## Setup

You need bash 4 or newer and the usual text tools (`awk`, `grep`, `sort`, `uniq`, `cut`, `head`, `wc`). `jq` is optional and only used in step 6. Nothing is downloaded and nothing is written outside a temporary directory.

```bash
cd courses/linux-devops/labs/01-text-pipelines
chmod +x make_log.sh questions.sh
./make_log.sh | head -3
```

```text
192.0.2.165 - - [02/Nov/2026:10:00:01 +0000] "GET /products/42 HTTP/1.1" 200 4477 "-" "Mozilla/5.0 (Macintosh)" 25
198.51.100.21 - - [02/Nov/2026:10:00:02 +0000] "GET /static/app.js HTTP/1.1" 200 933 "-" "curl/8.5.0" 1
192.0.2.143 - - [02/Nov/2026:10:00:04 +0000] "GET /products/99 HTTP/1.1" 200 3624 "-" "Mozilla/5.0 (Macintosh)" 67
```

`make_log.sh` prints the log to standard output. It uses its own small random number generator, so you get exactly the same 2,000 lines every time and on every machine. Each line is in the common "combined" log format with one extra field at the end: the response time in milliseconds. When awk splits a line on spaces, the fields you need are:

| Field | Example | Meaning |
|---|---|---|
| `$1` | `192.0.2.165` | client IP address |
| `$4` | `[02/Nov/2026:10:00:01` | timestamp (with a leading `[`) |
| `$6` | `"GET` | method (with a leading quote) |
| `$7` | `/products/42` | path |
| `$9` | `200` | status code |
| `$10` | `4477` | response size in bytes |
| `$NF` | `25` | last field: response time in ms |

The IP addresses come from the ranges reserved for documentation (RFC 5737), so they are not real hosts.

> [!NOTE]
> macOS ships bash 3.2, which is too old for these scripts. Install a newer bash (for example with Homebrew) and run `bash make_log.sh`, or use a Linux VM or WSL. The awk, sort and grep commands below work the same on macOS.

## Steps

1. **Count the lines.**

   ```bash
   ./make_log.sh | wc -l
   ```

   ```text
   2000
   ```

2. **Count each status code.** Pull out field 9, sort it so equal values sit next to each other, count runs with `uniq -c`, then sort by the count.

   ```bash
   ./make_log.sh | awk '{print $9}' | sort | uniq -c | sort -rn
   ```

   ```text
      1592 200
       184 401
        96 304
        56 404
        37 302
        35 500
   ```

   184 failed logins (401) and 35 server errors (500) are worth a closer look.

3. **Find the noisiest clients and who gets the 401s.**

   ```bash
   ./make_log.sh | awk '{print $1}' | sort | uniq -c | sort -rn | head -3
   ./make_log.sh | awk '$9 == 401 {print $1, $7}' | sort | uniq -c
   ```

   ```text
       184 203.0.113.7
        76 198.51.100.91
        72 198.51.100.77
       184 203.0.113.7 /login
   ```

   One address sends more than twice as many requests as anyone else, and every one of them is a failed `POST /login`. That pattern looks like password guessing. The awk condition `$9 == 401` is a filter: awk only runs the `print` for lines where it is true.

4. **Find when the 500s happened.** `substr($4, 14, 5)` cuts `HH:MM` out of `[02/Nov/2026:10:20:38`.

   ```bash
   ./make_log.sh | awk '$9 == 500 {print substr($4, 14, 5)}' | uniq -c
   ./make_log.sh | awk '$9 == 500 {print $7}' | sort | uniq -c
   ```

   ```text
         8 10:20
         6 10:21
         8 10:22
        10 10:23
         3 10:24
        14 /api/search?q=hat
        21 /api/search?q=shoes
   ```

   All errors fall between 10:20 and 10:24 and all are on `/api/search`. You do not need `sort` before `uniq -c` in the first command, because the log is already in time order.

5. **Find the slowest paths.** awk can keep running totals in arrays keyed by any string. This sums the last field per path, then prints the average.

   ```bash
   ./make_log.sh | awk '{s[$7] += $NF; n[$7]++}
     END {for (p in s) printf "%7.1f %5d  %s\n", s[p]/n[p], n[p], p}' | sort -rn | head -3
   ./make_log.sh | awk '{print $NF, $4, $7, $9}' | sort -rn | head -3
   ```

   ```text
     464.4   193  /api/search?q=shoes
     439.5   155  /api/search?q=hat
      47.8   162  /products/99
   2570 [02/Nov/2026:10:23:02 /api/search?q=hat 500
   2550 [02/Nov/2026:10:23:04 /api/search?q=hat 500
   2550 [02/Nov/2026:10:22:51 /api/search?q=shoes 500
   ```

   Search is about 10 times slower than other pages on average, and the slowest single requests are the failing ones. They waited about 2.5 seconds before failing, which looks like a timeout.

6. **Ask the same questions of JSON logs.** Many services log one JSON object per line. `jq` reads each line as an object, so you filter by name instead of by field number. Skip this step if you do not have `jq`.

   ```bash
   ./make_log.sh --json | head -1
   ./make_log.sh --json | jq -r 'select(.status >= 500) | .path' | sort | uniq -c
   ./make_log.sh --json | jq -s -c 'group_by(.status) | map({status: .[0].status, n: length})'
   ```

   ```text
   {"ip":"192.0.2.165","time":"2026-11-02T10:00:01Z","method":"GET","path":"/products/42","status":200,"bytes":4477,"ms":25,"agent":"Mozilla/5.0 (Macintosh)"}
        14 /api/search?q=hat
        21 /api/search?q=shoes
   [{"status":200,"n":1592},{"status":302,"n":37},{"status":304,"n":96},{"status":401,"n":184},{"status":404,"n":56},{"status":500,"n":35}]
   ```

   `-r` prints raw strings without quotes. `-s` ("slurp") reads all lines into one array first, which `group_by` needs. Slurping holds the whole file in memory, so avoid it on very large logs.

7. **Run all the questions from a saved file.** `questions.sh` writes the log into a `mktemp -d` directory, runs six pipelines on it, prints each pipeline before its answer and removes the directory on exit.

   ```bash
   ./questions.sh
   ```

   ```text
   log: access.log (2000 lines, 224983 bytes)

   == 1. Which status codes appear, and how often?
   $ awk '{print $9}' access.log | sort | uniq -c | sort -rn
      1592 200
   ...
   == 6. What are the 3 slowest single requests?
   $ awk '{print $NF, $4, $7, $9}' access.log | sort -rn | head -3
   2570 [02/Nov/2026:10:23:02 /api/search?q=hat 500
   ...
   (temporary directory /tmp/tmp.Z3JTaVt0X8 removed on exit)
   ```

   (Output shortened. The temporary directory name changes on every run.)

## Break it

Each of these runs without an error message and prints a plausible but wrong answer. That is the main risk with text pipelines.

1. **grep matches text, not fields.** Count the 500 errors with `grep`:

   ```bash
   ./make_log.sh | grep -c 500
   ./make_log.sh | awk '$9 == 500' | wc -l
   ./make_log.sh | grep 500 | awk '$9 != 500' | head -2
   ```

   ```text
   42
   35
   192.0.2.77 - - [02/Nov/2026:10:05:25 +0000] "GET /cart HTTP/1.1" 200 5001 "-" "Mozilla/5.0 (X11; Linux x86_64)" 17
   192.0.2.110 - - [02/Nov/2026:10:05:59 +0000] "GET /products/42 HTTP/1.1" 200 5004 "-" "Mozilla/5.0 (X11; Linux x86_64)" 50
   ```

   `grep 500` also matches a response size of 5001 bytes. Match on the field (`awk '$9 == 500'`) or anchor the pattern with its context (`grep '" 500 '`).

2. **sort without -n sorts text.** Find the slowest request:

   ```bash
   ./make_log.sh | awk '{print $NF}' | sort -r | head -3
   ./make_log.sh | awk '{print $NF}' | sort -rn | head -3
   ```

   ```text
   99
   99
   98
   2570
   2550
   2550
   ```

   Plain `sort` compares character by character, so `"99"` is greater than `"2570"` because `9` comes after `2`. Use `-n` for numbers. Text sort order also depends on your locale (`LANG`, `LC_ALL`). Set `LC_ALL=C` in scripts when you need the same order everywhere.

3. **Fields with spaces shift.** Count user agents by field number:

   ```bash
   ./make_log.sh | awk '{print $12}' | sort | uniq -c | sort -rn
   ./make_log.sh | awk -F'"' '{print $6}' | sort | uniq -c | sort -rn
   ```

   ```text
      1345 "Mozilla/5.0
       471 "curl/8.5.0"
       184 "python-requests/2.31"
       471 curl/8.5.0
       459 Mozilla/5.0 (iPhone)
       448 Mozilla/5.0 (Macintosh)
       438 Mozilla/5.0 (X11; Linux x86_64)
       184 python-requests/2.31
   ```

   The user agent contains spaces, so splitting on spaces cuts it into pieces and lumps three browsers together. Splitting on the quote character (`-F'"'`) treats each quoted part as one field. This also explains why `$NF` is safer than `$15` for the last field: the field count changes from line to line.

## Questions

1. Why does `uniq -c` usually need a `sort` in front of it? When can you skip the `sort`?
2. In step 3 you found one IP doing 184 failed logins in about 33 minutes. What would you check next before blocking it?
3. Why is `awk '$9 == 500'` more reliable than `grep ' 500 '` for this log format?
4. `questions.sh` runs each pipeline without `set -o pipefail`. What would go wrong with `sort -rn | head -3` if `pipefail` were on?
5. When would you choose JSON logs and `jq` over the plain text format?

## Solution notes

1. `uniq` only merges *adjacent* identical lines. Without `sort`, `200 200 401 200` counts as three runs, not two values. Run `./make_log.sh | awk '{print $9}' | uniq -c | wc -l` and you get 719 runs instead of 6 status codes. You can skip `sort` when the input is already grouped, such as minutes in a time-ordered log (step 4).
2. Check whether the address belongs to a known client (a monitoring probe, an office NAT), whether any of its logins succeeded (`awk '$1 == "203.0.113.7" && $9 != 401'`), and which usernames it tried (that needs the request body or an application log). Then rate limit or block it at the edge rather than in the app.
3. `grep` matches the pattern anywhere in the line: in sizes, latencies, paths or user agents. `awk '$9 == 500'` compares one field as a number, so a size of 5001 or a path containing `500` cannot match. Anchored grep patterns work too, but they depend on the exact characters around the field.
4. `head -3` exits after three lines. `sort` then writes into a closed pipe, gets `SIGPIPE` and exits with status 141. With `pipefail`, the pipeline reports 141, and under `set -e` the script stops even though the answer printed correctly. You will meet this again in the robust bash lab.
5. JSON lines suit logs that machines read first: fields have names, values with spaces cannot shift columns, and new fields do not break old queries. The plain format is shorter and easier to read by eye. Many teams log JSON and use `jq` (or their log platform) to query it.

Further reading:

- [GNU Awk User's Guide](https://www.gnu.org/software/gawk/manual/): fields, patterns, arrays and `printf`.
- [GNU Coreutils manual](https://www.gnu.org/software/coreutils/manual/): `sort`, `uniq`, `cut`, `wc` and `head`.
- [jq manual](https://jqlang.org/manual/): filters, `select`, `group_by` and `-s`.
- [RFC 5737](https://www.rfc-editor.org/rfc/rfc5737): the IPv4 address blocks reserved for documentation.
