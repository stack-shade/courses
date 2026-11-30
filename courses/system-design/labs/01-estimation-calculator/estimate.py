#!/usr/bin/env python3
"""Back-of-the-envelope estimation calculator.

Turns a handful of product assumptions into the numbers a design needs:
average and peak QPS, bandwidth, storage growth, cache memory and a rough
server count. Every output line shows the arithmetic so you can check it.

Usage:
    python3 estimate.py                       # default: a URL shortener
    python3 estimate.py --preset chat
    python3 estimate.py --dau 50e6 --writes-per-user 2 --read-write-ratio 100
    python3 estimate.py --peak-factor 1       # Break it: ignore peaks
    python3 estimate.py --sensitivity         # which input moves the answer most?

Python 3.10+, standard library only.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, replace

SECONDS_PER_DAY = 86_400

PRESETS = {
    # All presets are illustrative assumptions, not measurements of a real product.
    "url-shortener": dict(dau=100e6, writes_per_user=0.1, read_write_ratio=100,
                          object_bytes=500, response_bytes=500, retention_years=5,
                          replication=3, peak_factor=3, hot_fraction=0.2,
                          qps_per_server=2_000, headroom=0.5),
    "chat": dict(dau=50e6, writes_per_user=40, read_write_ratio=5,
                 object_bytes=200, response_bytes=200, retention_years=2,
                 replication=3, peak_factor=4, hot_fraction=0.05,
                 qps_per_server=5_000, headroom=0.5),
    "photo-feed": dict(dau=20e6, writes_per_user=0.5, read_write_ratio=50,
                       object_bytes=2_000_000, response_bytes=300_000, retention_years=10,
                       replication=3, peak_factor=3, hot_fraction=0.1,
                       qps_per_server=1_000, headroom=0.5),
}


@dataclass(frozen=True)
class Inputs:
    dau: float
    writes_per_user: float
    read_write_ratio: float
    object_bytes: float
    response_bytes: float
    retention_years: float
    replication: int
    peak_factor: float
    hot_fraction: float
    qps_per_server: float
    headroom: float


@dataclass(frozen=True)
class Result:
    write_qps: float
    read_qps: float
    peak_qps: float
    ingress_bps: float
    egress_bps: float
    storage_per_day: float
    storage_total: float
    cache_bytes: float
    servers: int


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB", "PB", "EB"):
        if abs(n) < 1000:
            return f"{n:,.1f} {unit}"
        n /= 1000
    return f"{n:,.1f} ZB"


def human_bits(bytes_per_s: float) -> str:
    bits = bytes_per_s * 8
    for unit in ("bit/s", "kbit/s", "Mbit/s", "Gbit/s", "Tbit/s"):
        if abs(bits) < 1000:
            return f"{bits:,.1f} {unit}"
        bits /= 1000
    return f"{bits:,.1f} Pbit/s"


def human_num(n: float) -> str:
    return f"{n:,.0f}"


def compute(i: Inputs) -> Result:
    writes_per_day = i.dau * i.writes_per_user
    write_qps = writes_per_day / SECONDS_PER_DAY
    read_qps = write_qps * i.read_write_ratio
    peak_qps = (write_qps + read_qps) * i.peak_factor
    ingress = write_qps * i.object_bytes
    egress = read_qps * i.response_bytes
    storage_per_day = writes_per_day * i.object_bytes
    storage_total = storage_per_day * 365 * i.retention_years * i.replication
    # Cache the hot fraction of one day's reads (a common first approximation).
    cache_bytes = read_qps * SECONDS_PER_DAY * i.hot_fraction * i.response_bytes
    usable_per_server = i.qps_per_server * (1 - i.headroom)
    servers = max(1, -(-int(peak_qps) // max(1, int(usable_per_server))))
    return Result(write_qps, read_qps, peak_qps, ingress, egress,
                  storage_per_day, storage_total, cache_bytes, servers)


def report(i: Inputs, r: Result) -> None:
    rows = [
        ("Writes per day", f"{human_num(i.dau)} DAU x {i.writes_per_user:g}",
         human_num(i.dau * i.writes_per_user)),
        ("Average write QPS", "writes/day / 86,400 s", f"{r.write_qps:,.0f} /s"),
        ("Average read QPS", f"write QPS x {i.read_write_ratio:g}", f"{r.read_qps:,.0f} /s"),
        ("Peak total QPS", f"(reads + writes) x {i.peak_factor:g}", f"{r.peak_qps:,.0f} /s"),
        ("Ingress bandwidth", f"write QPS x {human_bytes(i.object_bytes)}", human_bits(r.ingress_bps)),
        ("Egress bandwidth", f"read QPS x {human_bytes(i.response_bytes)}", human_bits(r.egress_bps)),
        ("New data per day", f"writes/day x {human_bytes(i.object_bytes)}", human_bytes(r.storage_per_day)),
        ("Total storage", f"day x 365 x {i.retention_years:g} y x {i.replication} copies",
         human_bytes(r.storage_total)),
        ("Cache for hot set", f"one day of reads x {i.hot_fraction:.0%}", human_bytes(r.cache_bytes)),
        ("App servers at peak", f"peak / ({human_num(i.qps_per_server)} x {1 - i.headroom:.0%} usable)",
         f"{r.servers}"),
    ]
    w0 = max(len(a) for a, _, _ in rows)
    w1 = max(len(b) for _, b, _ in rows)
    print(f"{'Quantity':<{w0}}  {'Arithmetic':<{w1}}  Result")
    print(f"{'-' * w0}  {'-' * w1}  {'-' * 14}")
    for a, b, c in rows:
        print(f"{a:<{w0}}  {b:<{w1}}  {c}")


def sensitivity(i: Inputs) -> None:
    """Double each input in turn and show how much each output moves."""
    base = compute(i)
    fields = ["dau", "writes_per_user", "read_write_ratio", "object_bytes",
              "response_bytes", "retention_years", "peak_factor", "hot_fraction"]
    print("\nSensitivity: effect of doubling one input (x = multiple of baseline)")
    print(f"{'Input doubled':<18} {'peak QPS':>9} {'egress':>8} {'storage':>8} {'cache':>7} {'servers':>8}")
    for f in fields:
        r = compute(replace(i, **{f: getattr(i, f) * 2}))
        print(f"{f:<18} {r.peak_qps / base.peak_qps:>8.2f}x {r.egress_bps / base.egress_bps:>7.2f}x "
              f"{r.storage_total / base.storage_total:>7.2f}x {r.cache_bytes / base.cache_bytes:>6.2f}x "
              f"{r.servers / base.servers:>7.2f}x")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--preset", choices=PRESETS, default="url-shortener")
    p.add_argument("--dau", type=float, help="daily active users")
    p.add_argument("--writes-per-user", type=float, help="writes per user per day")
    p.add_argument("--read-write-ratio", type=float, help="reads per write")
    p.add_argument("--object-bytes", type=float, help="bytes stored per write")
    p.add_argument("--response-bytes", type=float, help="bytes returned per read")
    p.add_argument("--retention-years", type=float)
    p.add_argument("--replication", type=int, help="copies of each object")
    p.add_argument("--peak-factor", type=float, help="peak QPS / average QPS")
    p.add_argument("--hot-fraction", type=float, help="share of daily reads worth caching")
    p.add_argument("--qps-per-server", type=float, help="measured QPS one server sustains")
    p.add_argument("--headroom", type=float, help="fraction of server capacity kept spare (0-0.9)")
    p.add_argument("--sensitivity", action="store_true", help="show which inputs matter most")
    a = p.parse_args()

    values = dict(PRESETS[a.preset])
    for key in values:
        v = getattr(a, key)
        if v is not None:
            values[key] = v
    i = Inputs(**values)
    print(f"Preset: {a.preset} (illustrative assumptions; override with flags)\n")
    report(i, compute(i))
    if a.sensitivity:
        sensitivity(i)


if __name__ == "__main__":
    main()
