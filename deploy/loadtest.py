#!/usr/bin/env python3
"""Closed-loop load test through Caddy, the way visitors arrive (docs/OPERATIONS.md, "Capacity").

Each request claims a different visitor address (CF-Connecting-IP, drawn from the 198.18.0.0/15
benchmarking range), so the per-visitor rate limits do not turn this into a test of the limiter.
Standard library only, so it runs in a bare python image next to the stack:

  docker run --rm --network coan-rehearsal_edge -v "$PWD/loadtest.py:/loadtest.py:ro" python:3.12-slim \
      python /loadtest.py --base http://caddy --path /zh --concurrency 16 --seconds 20

Prints one JSON line: requests per second, latency percentiles in milliseconds, and status counts.
Never point it at the production site: Cloudflare would see an attack, and visitors would feel it.
"""

from __future__ import annotations

import argparse
import http.client
import json
import random
import threading
import time
from collections import Counter
from urllib.parse import urlsplit


def visitor() -> str:
    n = random.getrandbits(17)
    return f"198.{18 + (n >> 16)}.{(n >> 8) & 255}.{n & 255}"


def connect(base: str) -> http.client.HTTPConnection:
    u = urlsplit(base)
    cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    return cls(u.hostname, u.port, timeout=30)


def worker(
    base: str, path: str, encoding: str, deadline: float, out: list[tuple[float, int]], lock: threading.Lock
) -> None:
    conn, mine = connect(base), []
    while (start := time.monotonic()) < deadline:
        headers = {"CF-Connecting-IP": visitor()}
        if encoding:
            headers["Accept-Encoding"] = encoding
        try:
            conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
            resp.read()
            status = resp.status
            if resp.will_close:
                conn.close()
                conn = connect(base)
        except (OSError, http.client.HTTPException):
            status = 0  # connection refused, reset or timed out
            conn.close()
            conn = connect(base)
        mine.append((time.monotonic() - start, status))
    with lock:
        out.extend(mine)


def percentile(sorted_values: list[float], q: float) -> float:
    return sorted_values[min(len(sorted_values) - 1, int(q * len(sorted_values)))] if sorted_values else 0.0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", default="http://127.0.0.1:8080")
    ap.add_argument("--path", default="/en")
    ap.add_argument("--concurrency", type=int, default=16)
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--warmup", type=float, default=3, help="seconds run first and not counted")
    ap.add_argument("--encoding", default="gzip", help="Accept-Encoding to send, as Cloudflare does; empty for none")
    args = ap.parse_args()

    for _phase, seconds in (("warmup", args.warmup), ("measure", args.seconds)):
        out: list[tuple[float, int]] = []
        lock = threading.Lock()
        deadline = time.monotonic() + seconds
        threads = [
            threading.Thread(target=worker, args=(args.base, args.path, args.encoding, deadline, out, lock))
            for _ in range(args.concurrency)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    latencies = sorted(d * 1000 for d, _ in out)
    statuses = Counter(s for _, s in out)
    ok = sum(n for s, n in statuses.items() if 200 <= s < 400)
    print(
        json.dumps(
            {
                "path": args.path,
                "concurrency": args.concurrency,
                "seconds": args.seconds,
                "requests": len(out),
                "rps": round(len(out) / args.seconds, 1),
                "p50_ms": round(percentile(latencies, 0.50), 1),
                "p95_ms": round(percentile(latencies, 0.95), 1),
                "p99_ms": round(percentile(latencies, 0.99), 1),
                "error_rate": round(1 - ok / len(out), 4) if out else None,
                "statuses": {str(k): v for k, v in sorted(statuses.items())},
            }
        )
    )


if __name__ == "__main__":
    main()
