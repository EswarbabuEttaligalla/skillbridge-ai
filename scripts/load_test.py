"""Small dependency-free load check against a running API.

Usage: python scripts/load_test.py [base_url] [requests] [concurrency]
Reports status counts and latency percentiles. This is a smoke-level load
check, not a substitute for staging load testing with realistic data.
"""
import concurrent.futures
import statistics
import sys
import time
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8123"
TOTAL = int(sys.argv[2]) if len(sys.argv) > 2 else 100
CONCURRENCY = int(sys.argv[3]) if len(sys.argv) > 3 else 10


def hit(_):
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(f"{BASE}/health", timeout=10) as response:
            return response.status, (time.perf_counter() - start) * 1000
    except Exception as exc:
        return type(exc).__name__, (time.perf_counter() - start) * 1000


started = time.perf_counter()
with concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
    results = list(pool.map(hit, range(TOTAL)))
elapsed = time.perf_counter() - started
latencies = sorted(ms for _status, ms in results)
statuses = {}
for status, _ms in results:
    statuses[status] = statuses.get(status, 0) + 1
print(f"requests={TOTAL} concurrency={CONCURRENCY} elapsed={elapsed:.2f}s "
      f"rps={TOTAL / elapsed:.1f}")
print(f"statuses={statuses}")
print(f"latency ms: p50={statistics.median(latencies):.1f} "
      f"p95={latencies[int(len(latencies) * 0.95) - 1]:.1f} max={latencies[-1]:.1f}")
