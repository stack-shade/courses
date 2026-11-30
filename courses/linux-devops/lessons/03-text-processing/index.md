---
title: "Text processing"
slug: "03-text-processing"
number: 3
module: "command-line"
summary: "grep, sed, awk, sort, uniq, cut and jq for answering questions about logs and data."
objectives:
  - "Search text with grep and regular expressions"
  - "Count, rank and slice text with cut, sort, uniq and wc"
  - "Transform and summarise text with sed and awk"
  - "Query JSON logs and API output on the command line with jq"
prerequisites: ["02-the-shell-and-files"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "GNU grep manual"
    url: "https://www.gnu.org/software/grep/manual/grep.html"
  - title: "GNU sed manual"
    url: "https://www.gnu.org/software/sed/manual/sed.html"
  - title: "GAWK: Effective AWK Programming"
    url: "https://www.gnu.org/software/gawk/manual/gawk.html"
  - title: "GNU Coreutils manual (sort, uniq, cut, wc, head, tail, tr)"
    url: "https://www.gnu.org/software/coreutils/manual/coreutils.html"
  - title: "regex(7): POSIX regular expressions (man7.org)"
    url: "https://man7.org/linux/man-pages/man7/regex.7.html"
  - title: "jq manual"
    url: "https://jqlang.org/manual/"
---

## Why this matters

At 10:05 the error-rate alert fires for the orders API. The dashboard shows the 5xx rate jumped from near zero to about 25% of requests. You have the web server's access log on the box: 2 GB, about 10 million lines. Your editor would take minutes to open it, if it opened at all.

You need answers in the next five minutes:

- How many requests failed, and with which status codes?
- Which endpoint is failing?
- Is it one client hammering the API, or everyone?
- How slow were the failing requests?

Every one of these is a one-line pipeline. `grep` finds the lines, `cut` or `awk` pulls out the field you care about, `sort` and `uniq -c` count and rank, and `jq` does the same for JSON. These tools stream: they read one line, handle it and move on, so they process a 2 GB file in seconds with almost no memory. Once you can write these pipelines, you stop guessing during incidents and start measuring.

## Mental model

Think of a text pipeline as an assembly line. Lines of text move from left to right. Each tool does one small job to every line that passes through, and hands the result to the next tool.

```mermaid
flowchart LR
    L["access.log"] --> G["grep: keep matching lines"]
    G --> C["awk or cut: keep one field"]
    C --> S["sort: group equal values"]
    S --> U["uniq -c: count each group"]
    U --> R["sort -rn: biggest first"]
    R --> H["head: top N"]
```

Notice the order. Filtering comes first, so later stages handle fewer lines. `sort` comes before `uniq`, because `uniq` only merges *adjacent* duplicates. Ranking comes last.

The tools fall into three groups:

- **Filters** decide which lines survive: `grep`, `head`, `tail`.
- **Slicers and transformers** change each line: `cut`, `tr`, `sed`, `awk`.
- **Aggregators** look across lines: `sort`, `uniq`, `wc`, and `awk` with its `END` block.

When you are not sure which tool to start with, ask what shape the data has and what you want out of it:

```mermaid
flowchart TD
    Q{"Is the data JSON?"} -->|"yes"| J["jq"]
    Q -->|"no"| F{"Need whole lines or one field?"}
    F -->|"whole lines"| G["grep"]
    F -->|"one field"| D{"Need math or conditions?"}
    D -->|"no, clean delimiter"| C["cut"]
    D -->|"yes"| A["awk"]
    F -->|"rewrite text"| S["sed"]
```

Notice that the first question is about structure, not size. Line tools work on any size of file, but they only understand lines and columns. As soon as the data is nested, the right tool changes.

For the rest of the lesson, we use this small sample access log. The last three fields are status code, response size in bytes and response time in seconds.

```text
203.0.113.7 - - [30/Nov/2026:10:00:01 +0000] "GET /api/orders HTTP/1.1" 200 512 0.041
198.51.100.23 - - [30/Nov/2026:10:00:02 +0000] "GET /health HTTP/1.1" 200 2 0.001
203.0.113.7 - - [30/Nov/2026:10:00:02 +0000] "POST /api/orders HTTP/1.1" 500 87 1.204
192.0.2.44 - - [30/Nov/2026:10:00:03 +0000] "GET /api/users/42 HTTP/1.1" 404 19 0.012
203.0.113.7 - - [30/Nov/2026:10:00:04 +0000] "GET /api/orders HTTP/1.1" 200 498 0.038
198.51.100.23 - - [30/Nov/2026:10:00:05 +0000] "GET /api/orders HTTP/1.1" 502 0 3.001
192.0.2.44 - - [30/Nov/2026:10:00:06 +0000] "GET /api/orders HTTP/1.1" 200 530 0.044
203.0.113.7 - - [30/Nov/2026:10:00:07 +0000] "POST /api/orders HTTP/1.1" 500 87 1.188
```

If you split each line on spaces, field 1 is the client IP, field 6 is the method (with a leading quote), field 7 is the path, field 9 is the status, field 10 is the size and field 11, the last, is the time.

## Searching with grep and regular expressions

### The everyday flags

`grep PATTERN FILE` prints every line that contains a match. The flags that matter most:

| Flag | Meaning | Example |
|---|---|---|
| `-i` | Ignore case | `grep -i error app.log` |
| `-v` | Invert: lines that do *not* match | `grep -v /health access.log` |
| `-c` | Count matching lines | `grep -c ' 500 ' access.log` |
| `-n` | Show line numbers | `grep -n POST access.log` |
| `-o` | Print only the matching part | `grep -oE '[0-9]{3} [0-9]+ [0-9.]+$'` |
| `-E` | Extended regular expressions | `grep -E '" 5[0-9]{2} '` |
| `-F` | Fixed string, no regex | `grep -F '[error]'` |
| `-r` | Search a directory recursively | `grep -rn TODO src/` |
| `-w` | Match whole words only | `grep -w 500` |
| `-A N`, `-B N`, `-C N` | Show N lines after, before or around | `grep -A 5 Traceback app.log` |

On the sample log, `grep -c ' 500 ' access.log` prints `2`. The spaces around `500` matter: without them, a response size of `1500` or a time of `0.500` would also match.

### Regular expressions in one page

A **regular expression** (regex) is a pattern language for text. The pieces you will use most:

- `.` matches any one character. `\.` matches a literal dot.
- `^` anchors to the start of a line and `$` to the end.
- `[0-9]`, `[a-z]`, `[^ ]` match one character from a set; `^` inside brackets negates it.
- `*` means zero or more of the previous item, `+` one or more, `?` zero or one, `{3}` exactly three.
- `(a|b)` matches `a` or `b`.

grep has two dialects. **Basic** regular expressions (BRE, the default) treat `+`, `?`, `|`, `{` and `(` as literal characters unless you escape them. **Extended** regular expressions (ERE, `grep -E`) treat them as operators. Use `-E` and save yourself the backslashes.

Find every 5xx response:

```bash
grep -E '" 5[0-9]{2} ' access.log
```

```text
203.0.113.7 - - [30/Nov/2026:10:00:02 +0000] "POST /api/orders HTTP/1.1" 500 87 1.204
198.51.100.23 - - [30/Nov/2026:10:00:05 +0000] "GET /api/orders HTTP/1.1" 502 0 3.001
203.0.113.7 - - [30/Nov/2026:10:00:07 +0000] "POST /api/orders HTTP/1.1" 500 87 1.188
```

The pattern anchors on the closing quote of the request, then a space, then a three-digit code starting with 5. That is far more precise than `grep 5`.

> [!TIP]
> Always put the pattern in single quotes. Otherwise the shell may expand `*`, `$` or `[...]` before grep sees them.

### Searching many files, compressed logs and the journal

Real logs rarely sit in one file. Log rotation leaves `app.log`, `app.log.1` and older files compressed as `app.log.2.gz` and so on. A few tools cover the variations:

- `grep -h 'timeout' app.log*` searches every uncompressed file and hides the file-name prefix that grep adds when it searches several files. Use `-l` to list only the names of files that match.
- `zgrep 'timeout' app.log.*.gz` searches gzip-compressed files without unpacking them on disk. `zcat app.log.*.gz | awk ...` streams the decompressed text into any pipeline.
- `grep -rn --include='*.py' 'TODO' src/` searches a source tree, limited to one file type.
- Services managed by systemd often log to the journal instead of a file. `journalctl -u nginx --since '10 min ago' --no-pager | grep -E ' 5[0-9]{2} '` feeds the journal into the same pipelines. Lesson 7 covers `journalctl` in depth.

The same filter-slice-count habit applies no matter where the text comes from. Once the lines are on stdin, the rest of the pipeline does not care whether they came from a file, a compressed archive, the journal or another program.

### Following a live log

`tail -f app.log | grep --line-buffered ERROR` shows new errors as they arrive. `tail -F` is better for logs that get rotated, because it reopens the file by name when it is replaced. `--line-buffered` makes GNU grep flush each line immediately when its output goes to another pipe instead of a terminal.

## Slicing, sorting and counting

### cut, tr and wc

`cut` extracts fields by a single-character delimiter. `-d' '` sets the delimiter to a space and `-f1` takes field 1:

```bash
cut -d' ' -f1 access.log         # client IPs
cut -d, -f2,4 data.csv           # columns 2 and 4 of a simple CSV
```

`cut` is fast and simple, but it treats every delimiter as a boundary, so two spaces in a row produce an empty field. For whitespace-aligned text, `awk` is easier.

`tr` translates or deletes characters: `tr a-z A-Z` uppercases, `tr -d '\r'` strips Windows line endings, and `tr -s ' '` squeezes repeated spaces. `wc -l` counts lines, `wc -c` bytes.

### sort and uniq

`sort` orders lines. By default it compares text, so `10` sorts before `9`. The flags to know:

- `-n` numeric, `-h` human sizes (`2K`, `1G`), `-r` reverse.
- `-k 2` sort by the second field; `-t ,` sets the field separator.
- `-u` keep only unique lines.

`uniq` removes **adjacent** duplicate lines, and `uniq -c` prefixes each with its count. Because it only compares neighbours, you almost always sort first. The classic "top N" idiom is `sort | uniq -c | sort -rn | head`.

Here is how the client IPs move through `cut | sort | uniq -c`:

```anim
{
  "type": "array",
  "title": "Counting client IPs in a pipe",
  "frames": [
    { "values": [".7", ".23", ".7", ".44", ".7", ".23", ".44", ".7"], "caption": "cut -d' ' -f1 emits one IP per line, in log order (last octet shown)." },
    { "values": [".7", ".23", ".7", ".44", ".7", ".23", ".44", ".7"], "highlight": [0, 2], "muted": [1], "caption": "uniq alone would fail: equal IPs at 0 and 2 are not neighbours." },
    { "values": [".44", ".44", ".23", ".23", ".7", ".7", ".7", ".7"], "highlight": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "sort puts equal values next to each other." },
    { "values": ["2 .44", "2 .23", "4 .7"], "done": [0, 1, 2], "caption": "uniq -c collapses each run and prefixes its count." },
    { "values": ["4 .7", "2 .23", "2 .44"], "done": [0], "pointers": { "top": 0 }, "caption": "sort -rn ranks by count: 203.0.113.7 sent 4 of 8 requests." }
  ]
}
```

Notice that the counting happens in the second-to-last step, and it only works because the sort before it made duplicates adjacent.

The real command and its output:

```bash
cut -d' ' -f1 access.log | sort | uniq -c | sort -rn | head -3
```

```text
      4 203.0.113.7
      2 198.51.100.23
      2 192.0.2.44
```

For very large files, `sort` spills to temporary files on disk when data does not fit in memory, so it still works on files bigger than RAM. `sort -S 1G` gives it more buffer, and `LC_ALL=C sort` compares raw bytes, which is much faster than locale-aware sorting and fine for IPs and codes.

## Editing streams with sed

**sed**, the stream editor, applies editing commands to each line. You will use one command 90% of the time: substitute.

```bash
sed 's/old/new/' file      # replace the first match on each line
sed 's/old/new/g' file     # replace every match on each line
sed -E 's/[0-9]+/N/g' file # extended regex, like grep -E
```

The delimiter does not have to be `/`. When the pattern contains slashes, use another character: `sed 's|/api/v1|/api/v2|g'`.

### Addresses: choosing which lines

A command can be limited to some lines:

```bash
sed -n '2,3p' access.log          # print only lines 2 to 3
sed -n '/ERROR/p' app.log         # print lines matching ERROR (like grep)
sed '/^#/d' app.conf              # delete comment lines
sed '/^$/d' app.conf              # delete blank lines
```

`-n` turns off automatic printing, so only lines you explicitly `p`rint appear.

A realistic use: mask the last octet of client IPs before sharing a log, with a capture group `\1` that reuses the matched text:

```bash
sed -E 's/^([0-9]+\.[0-9]+\.[0-9]+)\.[0-9]+/\1.x/' access.log | head -2
```

```text
203.0.113.x - - [30/Nov/2026:10:00:01 +0000] "GET /api/orders HTTP/1.1" 200 512 0.041
198.51.100.x - - [30/Nov/2026:10:00:02 +0000] "GET /health HTTP/1.1" 200 2 0.001
```

### Editing files in place

`sed -i` writes the result back to the file. That is how many config edits in scripts work:

```bash
sed -i.bak 's/^#\?PasswordAuthentication .*/PasswordAuthentication no/' /etc/ssh/sshd_config
```

> [!WARNING]
> `sed -i` overwrites the file and there is no undo. Run the same expression without `-i` first and read the output, or use `-i.bak` to keep a backup copy. On macOS and BSD, `-i` requires an argument (`sed -i '' ...`), so scripts written for GNU sed may fail there.

## Summarising with awk

**awk** is a small programming language built for columns. It splits each line into fields `$1`, `$2` ... `$NF` (`NF` is the number of fields, so `$NF` is the last), on runs of whitespace by default. A program is a list of `pattern { action }` pairs. The action runs on every line where the pattern is true.

```mermaid
flowchart TD
    B["BEGIN block: runs once, before input"] --> L["Read next line, split into $1..$NF"]
    L --> P{"Pattern true?"}
    P -->|"yes"| A["Run action"]
    P -->|"no"| M{"More lines?"}
    A --> M
    M -->|"yes"| L
    M -->|"no"| E["END block: print totals"]
```

Notice that `BEGIN` and `END` run once each, which is where you set up and print totals. Everything in between runs per line.

The common patterns, all run on the sample log:

```bash
awk '{print $9}' access.log | sort | uniq -c | sort -rn   # count status codes
awk '$NF > 1.0 {print $7, $NF}' access.log                 # slow requests
awk '{sum += $NF; n++} END {printf "avg %.3f s over %d requests\n", sum/n, n}' access.log
awk '$9 >= 500 {c[$7]++} END {for (p in c) print c[p], p}' access.log
```

```text
      4 200
      2 500
      1 502
      1 404
/api/orders 1.204
/api/orders 3.001
/api/orders 1.188
avg 0.691 s over 8 requests
3 /api/orders
```

The last line uses an **associative array**: `c[$7]++` adds one to a counter keyed by the path. It is the awk equivalent of `sort | uniq -c`, but done in memory in one pass. Note that `for (p in c)` visits keys in no guaranteed order, so pipe the result to `sort` when order matters.

Use `-F` to change the field separator: `awk -F: '{print $1, $7}' /etc/passwd` prints each user and their login shell. You can pass shell values in safely with `-v`: `awk -v limit=1.0 '$NF > limit'`.

Averages hide outliers, so during an incident you often want a percentile instead. Sort the latencies numerically, then have awk pick the value at the right position:

```bash
awk '{print $NF}' access.log | sort -n | awk '{v[NR] = $1} END {print "p95:", v[int(NR * 0.95)]}'
```

On the sample log this prints `p95: 1.204`. With eight values, 95% of 8 is 7.6, and `int()` rounds it down to position 7 in the sorted list, so this is a rough nearest-rank estimate. On a few hundred lines that is fine for triage. For dashboards and alerts, use the percentiles your metrics system computes, which lesson 28 covers.

When an awk one-liner grows past a couple of patterns, move it into a script file or a small Python program. awk is for quick answers, not applications.

## JSON on the command line with jq

Many services log JSON, one object per line, and most APIs return JSON. `grep` can find lines in JSON, but it cannot reliably pull out a field, because the field order and spacing can vary. **jq** parses JSON and lets you select and reshape it.

A sample structured log, `events.jsonl`:

```text
{"ts":"2026-11-30T10:00:01Z","level":"info","service":"orders","msg":"created","ms":41}
{"ts":"2026-11-30T10:00:02Z","level":"error","service":"orders","msg":"db timeout","ms":1204}
{"ts":"2026-11-30T10:00:03Z","level":"info","service":"users","msg":"lookup","ms":12}
{"ts":"2026-11-30T10:00:05Z","level":"error","service":"payments","msg":"upstream 502","ms":3001}
```

The core ideas:

- `.` is the whole input; `.service` is a field; `.items[]` iterates an array.
- `|` inside a jq program pipes values between filters, like the shell pipe.
- `select(condition)` keeps values where the condition is true.
- `-r` prints raw strings without quotes; `-c` prints compact one-line JSON.
- `-s` (slurp) reads all input objects into one array, so you can aggregate.

```bash
jq -c 'select(.level == "error") | {service, msg}' events.jsonl
jq -r 'select(.ms > 1000) | "\(.service)\t\(.ms)"' events.jsonl
jq -s 'map(.ms) | add / length' events.jsonl
jq -sc 'group_by(.service) | map({service: .[0].service, n: length})' events.jsonl
```

```text
{"service":"orders","msg":"db timeout"}
{"service":"payments","msg":"upstream 502"}
orders	1204
payments	3001
1064.5
[{"service":"orders","n":2},{"service":"payments","n":1},{"service":"users","n":1}]
```

jq is just as useful for API output and tool output: `kubectl get pods -o json | jq -r '.items[].metadata.name'` or `curl -s https://api.example.com/health | jq .status`. jq is not always installed by default; it is in the standard repositories as `jq` on both families (`sudo apt install jq` or `sudo dnf install jq`).

## Worked example

Back to the 10:05 alert. The real log is 2 GB; here we run the same pipelines on the sample and show what each answers.

```anim
{
  "type": "terminal",
  "title": "Triage a 5xx spike from the access log",
  "frames": [
    { "lines": ["$ wc -l < access.log", "8", "$ grep -cE '\" 5[0-9]{2} ' access.log", "3"], "caption": "Three of eight requests are 5xx: 37.5% in this sample." },
    { "lines": ["$ awk '$9 >= 500 {print $9}' access.log | sort | uniq -c", "      2 500", "      1 502"], "caption": "Two 500s from the app, one 502 from the proxy." },
    { "lines": ["$ awk '$9 >= 500 {print $6, $7}' access.log | sort | uniq -c", "      1 \"GET /api/orders", "      2 \"POST /api/orders"], "caption": "Every failure is on /api/orders, mostly POST." },
    { "lines": ["$ awk '$9 >= 500 {print $1}' access.log | sort | uniq -c", "      1 198.51.100.23", "      2 203.0.113.7"], "caption": "Two different clients fail, so it is not one bad caller." },
    { "lines": ["$ awk '$9 >= 500 {s+=$NF; n++} END {print s/n}' access.log", "1.79767"], "caption": "Failures average about 1.8 s, versus about 31 ms for successes." }
  ]
}
```

Notice how each command reuses the same filter, `$9 >= 500`, and changes only which field it prints. That is the pattern: filter once, then slice by each dimension in turn.

Step by step:

1. **Size the problem.** `wc -l` gives total requests and `grep -cE` counts 5xx lines. On the sample, 3 of 8 (37.5%). On the real 10-million-line log, the same two commands run in seconds.
2. **Split by status.** Two `500`s and one `502`. A 500 comes from the app; a 502 usually means the proxy could not get a valid response from the app.
3. **Split by endpoint.** All failures hit `/api/orders`, and the POSTs (creating orders) fail more. Health checks and user lookups are fine, so the server is up and the problem is specific.
4. **Split by client.** Failures come from more than one IP, so this is not one misbehaving client.
5. **Check latency.** Failing requests average 1.8 s; successful ones about 0.03 s. Slow failures on a write path point at a dependency, such as the database, timing out.
6. **Cross-check the app log.** `jq -c 'select(.level == "error") | {service, msg}' events.jsonl` shows `db timeout` in the orders service. Hypothesis confirmed in under five minutes, without opening an editor.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| `grep` | Fastest filter, simple, everywhere | Line-level only; no fields or math | Finding lines by pattern |
| `cut` | Very fast, tiny syntax | Single-character delimiter; breaks on repeated spaces | Fixed-delimiter data like simple CSV or `/etc/passwd` |
| `sort \| uniq -c` | Counts anything; works on files bigger than RAM | Sorts everything, which costs time on huge inputs | Top-N questions |
| `sed` | Quick substitutions and in-place edits | Hard to read beyond one expression; `-i` differs on macOS | Find-and-replace, config edits in scripts |
| `awk` | Fields, conditions, sums and maps in one pass | Becomes cryptic as programs grow | Per-column filters and totals |
| `jq` | Correct JSON parsing and reshaping | Extra install; its own language | Structured logs, API and tool output |

Failure modes to plan for:

- **Format drift.** A log format change moves the status from field 9 to field 10, and your awk silently counts the wrong column. Check a few raw lines before trusting a count.
- **Quoted fields.** CSV with commas inside quotes breaks `cut -d,` and `awk -F,`. Use a real CSV parser for that data.
- **Locale surprises.** Sorting and character ranges depend on the locale. Use `LC_ALL=C` for byte-wise, predictable and faster results.
- **Huge single lines.** Minified JSON on one line defeats line-based tools. Use jq.

## Common mistakes

- **`uniq` without `sort`:** duplicates that are not adjacent are counted separately, so counts are wrong. Always `sort | uniq -c`.
- **Unanchored patterns:** `grep 500` also matches sizes, times and IDs. Anchor on surrounding characters, as in `'" 5[0-9]{2} '`.
- **Parsing JSON with grep and cut:** it breaks as soon as field order or spacing changes. Use `jq`.
- **`sed -i` without a dry run:** a wrong regex rewrites the file with no undo. Run without `-i` first, or use `-i.bak`.
- **Forgetting single quotes around patterns:** the shell expands `$9` or `*` before awk or grep sees them. Single-quote every program and pattern.
- **Sorting numbers as text:** `sort` puts `10` before `9`. Use `sort -n`, or `sort -h` for sizes like `2G`.

## In an interview

SRE and DevOps interviews often hand you a log and ask "which IP made the most requests?" or "what is the error rate per endpoint?", sometimes as a live terminal task. Backend interviews ask how you would find a failing request in production logs, and whether your service should log JSON.

A strong answer reaches for a pipeline instead of a script: filter with `grep` or an awk pattern, slice the field, `sort | uniq -c | sort -rn | head`. It explains why `sort` comes before `uniq`, uses `-E` and anchors in regexes, chooses `awk` when it needs math, and uses `jq` for structured logs. Mentioning that these tools stream, so file size barely matters for memory, shows you understand why they scale.

Likely follow-ups:

- **"How would you get the 95th percentile latency from the log?"** Extract the latency field, `sort -n`, then pick the line at 95% of the count, for example with `awk` reading the sorted list and `NR == int(n*0.95)`. In production, use your metrics system instead.
- **"The log is 50 GB and rotated across many gzip files. Now what?"** Use `zgrep` or `zcat file.gz | ...` to stream compressed files, run per-file in parallel with `xargs -P`, and sort with `LC_ALL=C`.
- **"Why log as JSON?"** Fields are named and typed, so tools like jq and log platforms can filter by field without fragile column positions.

## Practice

1. Write a pipeline that prints the five most requested paths in `access.log`, most frequent first.

> [!TIP]
> **Answer:** `awk '{print $7}' access.log | sort | uniq -c | sort -rn | head -5`. awk takes field 7, the path; `sort | uniq -c` counts each; `sort -rn` ranks by count.

2. What does `grep -v /health access.log | awk '$9 == 200' | wc -l` print for the sample log?

> [!TIP]
> **Answer:** `3`. There are four 200 responses, and one of them is `/health`, which `grep -v` removed first.

3. Using `events.jsonl`, write a jq command that prints the `msg` of every error from the `orders` service as raw text.

> [!TIP]
> **Answer:** `jq -r 'select(.level == "error" and .service == "orders") | .msg' events.jsonl`, which prints `db timeout`.

## Recap

- Text tools stream line by line, so they handle multi-gigabyte logs with little memory.
- Filter first with `grep`; use `-E`, anchors and single quotes for precise patterns.
- `sort | uniq -c | sort -rn | head` answers most "top N" questions; `uniq` needs sorted input.
- `sed 's/a/b/g'` substitutes; preview before `sed -i`, or keep a `.bak`.
- `awk` splits fields, filters with patterns and sums in `END`; `$NF` is the last field.
- `jq` parses JSON: `select`, `-r`, `-c` and `-s` cover most needs.
- During an incident, keep the same filter and slice by status, endpoint, client and latency in turn.

## Further reading

- [GNU grep manual](https://www.gnu.org/software/grep/manual/grep.html): every flag, plus the exact BRE and ERE syntax grep accepts.
- [GNU sed manual](https://www.gnu.org/software/sed/manual/sed.html): addresses, commands and the GNU extensions such as `-i` and `-E`.
- [GAWK: Effective AWK Programming](https://www.gnu.org/software/gawk/manual/gawk.html): the complete awk language with many log-processing examples.
- [GNU Coreutils manual](https://www.gnu.org/software/coreutils/manual/coreutils.html): `sort`, `uniq`, `cut`, `tr`, `wc`, `head` and `tail` in detail.
- [regex(7)](https://man7.org/linux/man-pages/man7/regex.7.html): POSIX basic and extended regular expressions.
- [jq manual](https://jqlang.org/manual/): filters, `select`, `map`, `group_by` and output options.
