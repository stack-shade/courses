---
title: "Text processing"
subtitle: "Module 1: The Linux command line"
---

<!-- layout: title -->
# Text processing
Answer questions about logs in one line with grep, sort, awk and jq.

???
In this lesson we turn the shell into a log analysis tool. We cover grep for finding lines, sort and uniq for counting, sed for editing, awk for columns and jq for JSON. By the end you can triage an error spike in minutes.

---

<!-- layout: numbers -->
# An error spike, a big log
- **25%** of requests returning 5xx
- **2 GB** access log, about **10 million** lines
- **5 minutes** to find what is failing

???
The alert fires and the error rate jumps. The access log is far too big for an editor. Pipelines of small text tools stream through it in seconds and use almost no memory.

---

<!-- layout: diagram -->
# A pipeline is an assembly line
```mermaid
flowchart LR
    L["log"] --> G["grep: filter"]
    G --> C["awk: one field"]
    C --> S["sort"]
    S --> U["uniq -c"]
    U --> R["sort -rn"]
    R --> H["head"]
```
Filter first, sort before uniq, rank last.

???
Each tool does one job to every line that passes. Filter early so later stages see fewer lines. Sort before uniq, because uniq only merges neighbours. Then rank and keep the top few.

---

<!-- layout: bullets -->
# grep flags you will use daily
- `-i` ignore case, `-v` invert, `-c` count
- `-n` line numbers, `-o` only the match
- `-E` extended regex, `-F` fixed string
- `-r` recursive, `-C 3` context lines

???
These cover nearly every search. Use dash E so plus, question mark and braces work without backslashes. Use dash F when your search text contains regex characters you mean literally.

---

<!-- layout: code -->
# Anchor your patterns
```bash
grep -c 500 access.log          # also matches 1500 and 0.500
grep -c ' 500 ' access.log      # status field only: 2
grep -E '" 5[0-9]{2} ' access.log   # every 5xx line
```

???
An unanchored pattern matches sizes, times and IDs too. Anchor on the characters around the field. The last line matches the closing quote of the request, a space, then any code starting with five.

---

<!-- layout: section -->
# Count and rank
sort, uniq and friends.

???
Most incident questions are top-N questions: which client, which endpoint, which status. The sort and uniq idiom answers all of them.

---

<!-- layout: anim -->
# Why sort comes before uniq

```anim
{
  "type": "array",
  "title": "Counting client IPs in a pipe",
  "frames": [
    { "values": [".7", ".23", ".7", ".44", ".7", ".23", ".44", ".7"], "caption": "cut emits one IP per line, in log order." },
    { "values": [".7", ".23", ".7", ".44", ".7", ".23", ".44", ".7"], "highlight": [0, 2], "muted": [1], "caption": "Equal IPs are not neighbours, so uniq alone fails." },
    { "values": [".44", ".44", ".23", ".23", ".7", ".7", ".7", ".7"], "caption": "sort makes equal values adjacent." },
    { "values": ["2 .44", "2 .23", "4 .7"], "done": [0, 1, 2], "caption": "uniq -c collapses each run with a count." },
    { "values": ["4 .7", "2 .23", "2 .44"], "done": [0], "pointers": { "top": 0 }, "caption": "sort -rn ranks: .7 sent 4 of 8." }
  ]
}
```

`cut -d' ' -f1 access.log | sort | uniq -c | sort -rn`

???
cut pulls out the IP from every line, in the order they arrived. uniq only compares neighbours, so on its own it would count the same IP several times. sort groups equal values, uniq dash c counts each group, and a numeric reverse sort ranks them. The top client sent four of the eight requests.

---

<!-- layout: compare -->
# cut versus awk for fields
## cut
- One-character delimiter
- Very fast, tiny syntax
- Repeated spaces make empty fields
## awk
- Splits on runs of whitespace
- Conditions, sums, maps
- `$NF` is the last field

???
cut is great for clean delimited data like slash etc slash passwd. awk handles messy whitespace and can filter and add up as it goes. When in doubt for logs, reach for awk.

---

<!-- layout: code -->
# sed: substitute and edit
```bash
sed 's/old/new/g' file                 # every match per line
sed -n '2,3p' access.log               # print lines 2-3
sed '/^#/d' app.conf                   # drop comments
sed -E 's/^([0-9]+\.[0-9]+\.[0-9]+)\.[0-9]+/\1.x/' access.log
sed -i.bak 's/^Port .*/Port 2222/' sshd_config   # keeps a backup
```

???
Substitution is ninety percent of sed. Addresses limit commands to certain lines. The capture group example masks the last octet of each IP before you share a log. Always preview before dash i, or keep a backup with dash i dot bak.

---

<!-- layout: diagram -->
# How awk runs a program
```mermaid
flowchart TD
    B["BEGIN once"] --> L["Read line, split fields"]
    L --> P{"Pattern true?"}
    P -->|"yes"| A["Action"]
    P -->|"no"| L
    A --> L
    L --> E["END once"]
```
Per-line work in the middle, totals in END.

???
awk runs BEGIN once, then reads each line, splits it into fields and runs the action when the pattern matches. When input ends, it runs END once. That is where you print sums and averages.

---

<!-- layout: code -->
# awk one-liners for logs
```bash
awk '{print $9}' access.log | sort | uniq -c | sort -rn
awk '$NF > 1.0 {print $7, $NF}' access.log
awk '{s += $NF; n++} END {printf "avg %.3f s\n", s/n}' access.log
awk '$9 >= 500 {c[$7]++} END {for (p in c) print c[p], p}' access.log
```

???
The first counts status codes. The second lists slow requests. The third averages response time, here zero point six nine one seconds. The last counts errors per path with an associative array, which is uniq dash c done in memory.

---

<!-- layout: code -->
# jq for JSON logs
```bash
jq -c 'select(.level == "error") | {service, msg}' events.jsonl
jq -r 'select(.ms > 1000) | "\(.service)\t\(.ms)"' events.jsonl
jq -s 'map(.ms) | add / length' events.jsonl
```

???
grep cannot reliably pull fields out of JSON, because order and spacing vary. jq parses it. select keeps matching objects, dash r prints raw text, and dash s slurps every line into one array so you can aggregate.

---

<!-- layout: anim -->
# Triage the spike

```anim
{
  "type": "terminal",
  "title": "Triage a 5xx spike",
  "frames": [
    { "lines": ["$ grep -cE '\" 5[0-9]{2} ' access.log", "3"], "caption": "Three of eight requests are 5xx." },
    { "lines": ["$ awk '$9 >= 500 {print $9}' access.log | sort | uniq -c", "      2 500", "      1 502"], "caption": "Two app errors, one proxy error." },
    { "lines": ["$ awk '$9 >= 500 {print $6, $7}' access.log | sort | uniq -c", "      1 \"GET /api/orders", "      2 \"POST /api/orders"], "caption": "All failures are on /api/orders." },
    { "lines": ["$ awk '$9 >= 500 {s+=$NF; n++} END {print s/n}' access.log", "1.79767"], "caption": "Failures take about 1.8 s: a slow dependency." }
  ]
}
```

Same filter, different field each time.

???
First count the 5xx lines. Then split by status: mostly 500 from the app. Then split by endpoint: everything is on orders. Finally average latency for failures, about one point eight seconds, which points to a slow dependency such as the database.

---

<!-- layout: statement -->
# Filter once, slice many ways
Keep the same filter and change only the field you print.

???
This is the incident habit. Status, endpoint, client and latency are four views of the same failing lines. Each view takes one edit to the previous command.

---

<!-- layout: quiz -->
# `uniq -c` on unsorted IPs lists the same IP on several lines. Why?
- uniq is case sensitive
- uniq only merges adjacent duplicate lines (correct)
- uniq needs the -n flag for numbers
- The log has invisible characters

???
uniq compares each line with the one before it. Equal lines that are not neighbours count as separate runs. Sort first, then uniq.

---

<!-- layout: recap -->
# Recap
- Text tools stream, so log size barely matters for memory
- grep with `-E`, anchors and single quotes
- `sort | uniq -c | sort -rn | head` for top N
- sed to substitute; preview before `-i`
- awk for fields and totals, jq for JSON

???
Filter, slice, count and rank: that pattern answers most questions about logs. Preview any in-place edit before you run it. Next lesson moves from files to who is allowed to touch them: users, permissions and sudo.
