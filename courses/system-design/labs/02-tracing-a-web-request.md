---
title: "Tracing a web request"
slug: 02-tracing-a-web-request
order: 2
stage: A
summary: "Measure where the time goes in one HTTPS request (DNS, TCP, TLS, server time, transfer) with dig, curl timing variables and the browser network waterfall."
level: beginner
estimatedMinutes: 50
status: draft
prerequisites: [04-internet-fundamentals]
tools: [dig, curl, python3, browser-devtools]
lastReviewed: 2026-11-29
---

## Goal

You will split the latency of a real HTTPS request into phases and explain each phase:

- DNS lookup: name to IP address.
- TCP connect: one round trip for the three-way handshake.
- TLS handshake: one more round trip with TLS 1.3, two with TLS 1.2.
- Time to first byte: the server's processing time plus one round trip.
- Content transfer.

You will also see what connection reuse, DNS caching, HTTP/2 and HTTP/3 change. Background: [Internet fundamentals](../lessons/04-internet-fundamentals.md).

## Setup

You need:

- `dig` (package `dnsutils` on Debian/Ubuntu, `bind-utils` on Fedora/RHEL, preinstalled on macOS).
- `curl` 7.61 or newer. Check with `curl --version`. The `Features:` line shows `HTTP2` and maybe `HTTP3`.
- A Chromium-based browser or Firefox for the devtools part.
- Python 3.10+ for the small summary script.

Pick two targets: one site close to you, such as a local news site, and one far away, such as a site hosted on another continent. The examples use `example.com`. Replace it with your own targets.

Create a curl format file called `curl-timing.txt`:

```text
    dns_lookup:  %{time_namelookup}s\n
   tcp_connect:  %{time_connect}s\n
 tls_handshake:  %{time_appconnect}s\n
 ttfb (start):   %{time_starttransfer}s\n
         total:  %{time_total}s\n
  http_version:  %{http_version}\n
     remote_ip:  %{remote_ip}\n
     http_code:  %{http_code}\n
 size_download:  %{size_download} bytes\n
```

Every curl timing is **cumulative from the start of the request**, not a per-phase duration. `time_connect` includes DNS. `time_appconnect` includes DNS and TCP. You subtract neighbours to get the phase durations.

## Steps

### 1. Resolve the name

```bash
dig example.com A +noall +answer +stats
dig example.com AAAA +short
dig example.com A +trace | tail -n 20
```

Note three things: the IP addresses, the TTL (second column of the answer) and `Query time`. Run the first command twice. The second query is usually answered from your resolver's cache, so the query time is close to 0 ms. The TTL also counts down.

### 2. Time a cold request

```bash
curl -s -o /dev/null -w "@curl-timing.txt" https://example.com/
```

### 3. Turn cumulative timings into phases

Save this as `phases.py`. It runs curl five times and prints each phase as its own duration in milliseconds.

```python
"""Run curl several times and print per-phase durations in milliseconds (Lab 02)."""
import subprocess
import sys

URL = sys.argv[1] if len(sys.argv) > 1 else "https://example.com/"
RUNS = int(sys.argv[2]) if len(sys.argv) > 2 else 5
FMT = "%{time_namelookup} %{time_connect} %{time_appconnect} %{time_starttransfer} %{time_total} %{http_version}"

print(f"{'run':>3} {'dns':>6} {'tcp':>6} {'tls':>6} {'server+rtt':>10} {'transfer':>9} {'total(ms)':>10}  http")
for run in range(1, RUNS + 1):
    out = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", FMT, URL],
                         capture_output=True, text=True, timeout=30, check=True).stdout.split()
    dns, connect, appconnect, start, total = (float(x) * 1000 for x in out[:5])
    if appconnect == 0:          # plain http:// has no TLS phase
        appconnect = connect
    print(f"{run:>3} {dns:>6.1f} {connect - dns:>6.1f} {appconnect - connect:>6.1f} "
          f"{start - appconnect:>10.1f} {total - start:>9.1f} {total:>10.1f}  {out[5]}")
```

Run it against both targets:

```bash
python3 phases.py https://example.com/
python3 phases.py https://your-far-away-site.example/
```

### 4. Estimate the round-trip time

```bash
ping -c 5 example.com
```

Many hosts block ICMP. If `ping` fails, use the `tcp` column from step 3 as your RTT: a TCP handshake costs one round trip before curl can send data.

### 5. Reuse one connection

curl reuses a connection when you give it several URLs in one command:

```bash
curl -s -o /dev/null -o /dev/null \
  -w "tcp=%{time_connect} tls=%{time_appconnect} ttfb=%{time_starttransfer} total=%{time_total}\n" \
  https://example.com/ https://example.com/
```

The second line should show `tcp` and `tls` close to 0, because no new handshake took place.

### 6. Compare protocol versions

```bash
curl -s -o /dev/null -w "%{http_version} %{time_appconnect} %{time_total}\n" --http1.1 https://example.com/
curl -s -o /dev/null -w "%{http_version} %{time_appconnect} %{time_total}\n" --http2   https://example.com/
curl -s -o /dev/null -w "%{http_version} %{time_appconnect} %{time_total}\n" --http3   https://example.com/
curl -sI https://example.com/ | grep -i -E "^(alt-svc|server|cache-control|age|cf-cache-status|x-cache)"
```

`--http3` works only if your curl was built with HTTP/3 support. If it was not, curl prints `option --http3: is unknown` (older builds) or `the installed libcurl version doesn't support this` (newer builds without HTTP/3). Skip that line in either case. An `alt-svc: h3=":443"` header means the server offers HTTP/3 over QUIC.

### 7. Read the browser waterfall

1. Open devtools (F12), go to the **Network** tab, tick **Disable cache** and reload the page.
2. Right-click the column header and enable **Protocol** and **Remote Address**.
3. Click the main document request and open **Timing**. You will see *Queueing*, *Stalled*, *DNS Lookup*, *Initial connection*, *SSL*, *Request sent*, *Waiting for server response (TTFB)* and *Content Download*.
4. Look at the full page: count the requests, note how many go to other domains, and find the request with the longest TTFB.
5. Untick **Disable cache** and reload. Note which requests now say `(memory cache)` or `(disk cache)`, or return `304`.

## Expected results

From a home or cloud connection to a site behind a CDN, `phases.py` prints something like this. Your numbers will differ. The shape is what matters.

```text
run    dns    tcp    tls server+rtt  transfer  total(ms)  http
  1   38.2   40.1   55.2       46.7       0.0      180.3  2
  2    4.1   40.0   61.7       43.3       0.1      149.2  2
  3    7.3   39.1   60.8       44.7       0.1      152.0  2
  4    4.1   43.3   64.8       44.8       0.1      157.0  2
  5    1.0   31.9   44.9       38.6       0.1      116.4  2
```

Step 5 (connection reuse) prints two lines like these. The second request pays no handshake:

```text
tcp=0.035470 tls=0.094382 ttfb=0.134222 total=0.134291
tcp=0.000023 tls=0.000023 ttfb=0.038859 total=0.038927
```

What to check:

- **DNS** is 10 to 150 ms on run 1. On later runs it is under 5 ms, because the OS or resolver cache answers. If every run is slow, your system may not cache DNS. That is common on Linux without `systemd-resolved` or `nscd`.
- **TCP** is close to one RTT: 1 to 20 ms to a nearby CDN edge, 80 to 250 ms to another continent.
- **TLS** is one to two RTTs. It is close to TCP time with TLS 1.3 and about double with TLS 1.2.
- **server+rtt** (`starttransfer - appconnect`) is one RTT plus server processing. A cached CDN response adds 1 to 5 ms of processing. A dynamic page that misses the cache can add 50 to 500 ms.
- With connection reuse (step 5), the second request skips DNS, TCP and TLS. Its total is roughly one RTT plus server time.
- The far-away target makes `tcp`, `tls` and `server+rtt` grow by the same amount, because each one includes at least one round trip.
- In the browser, a typical news page makes 50 to 300 requests to 10 to 40 domains. Each new domain pays its own DNS, TCP and TLS cost.

## Break it

1. **Force a slow DNS path.** Add `--dns-servers 1.1.1.1` (needs curl built with c-ares) or query a distant resolver with `dig @9.9.9.9 example.com`. Compare query times.
2. **Skip DNS.** `curl --resolve example.com:443:<ip-from-dig> -w "@curl-timing.txt" -s -o /dev/null https://example.com/`. `dns_lookup` drops to almost 0.
3. **Bypass the CDN cache.** Add a unique query string: `https://example.com/?nocache=$RANDOM`. If the site varies its cache key on the query string, `server+rtt` rises and the `age` or `x-cache` header changes.
4. **Throttle the browser.** In devtools set the throttling to **Slow 4G** and reload. Every round trip now costs hundreds of milliseconds. Pages with many domains and render-blocking scripts suffer most.
5. **Time out.** `curl --connect-timeout 0.05 https://far-away-site.example/`. If one RTT is longer than 50 ms, curl fails with `Connection timed out`. Remember this when you set client timeouts in [Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md).

## Reflection

- How many round trips does a cold HTTPS request with TLS 1.3 need before the first response byte arrives? Count DNS separately.
- Why does a CDN reduce TCP and TLS time even for content it cannot cache?
- What does HTTP/3 change in the handshake, and why does it help on lossy mobile networks?
- Your API's p99 latency budget is 200 ms. Clients are 150 ms RTT away and open a new connection per request. Is the budget achievable? What would you change?

## Solution notes

- A cold HTTPS/1.1 or HTTP/2 request over TLS 1.3 costs: DNS (0 to 1 RTT to the resolver, often cached), plus 1 RTT for TCP, plus 1 RTT for TLS, plus 1 RTT for the request and response. That is 3 RTTs before the first byte, not counting DNS. TLS 1.2 adds one more. HTTP/3 merges the transport and TLS handshakes into 1 RTT over QUIC, and 0-RTT resumption can send data in the first flight.
- A CDN edge is physically closer, so each of those RTTs is shorter. The edge also keeps warm, reused connections to the origin. The long-haul handshakes are paid once and shared by many users.
- Reusing connections (keep-alive, HTTP/2 multiplexing, connection pools in service clients) removes 2 RTTs from every request after the first. For service-to-service calls this is usually the cheapest latency win available.
- The 200 ms question: a new connection costs 3 × 150 = 450 ms before the first byte, so the budget fails on round trips alone. Fixes: reuse connections, terminate TLS at a nearby edge, move compute closer to users ([Multi-region architecture](../lessons/22-multi-region-architecture.md)), or relax the target for cold requests.
- curl's `time_starttransfer` includes server processing. To separate network time from server time, compare against a server-side timing header (`Server-Timing`) or the server's access log.
