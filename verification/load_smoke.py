"""Small read-only concurrency smoke test for the API health endpoint."""

import concurrent.futures
import json
import os
import statistics
import sys
import time
from urllib.request import urlopen


URL = os.getenv("WORKSPHERE_HEALTH_URL", "http://127.0.0.1:8011/api/v1/health/")
REQUESTS = int(os.getenv("LOAD_SMOKE_REQUESTS", "120"))
WORKERS = int(os.getenv("LOAD_SMOKE_WORKERS", "12"))


def check_health(_index):
    started = time.perf_counter()
    with urlopen(URL, timeout=5) as response:
        payload = json.loads(response.read())
        if response.status != 200 or payload.get("status") != "ok":
            raise RuntimeError(f"Unexpected health response: {response.status} {payload!r}")
    return time.perf_counter() - started


started = time.perf_counter()
with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as executor:
    outcomes = list(executor.map(check_health, range(REQUESTS)))
elapsed = time.perf_counter() - started
ordered = sorted(outcomes)
p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
print(
    f"requests={len(outcomes)} workers={WORKERS} errors=0 "
    f"throughput_per_second={len(outcomes) / elapsed:.1f} "
    f"median_ms={statistics.median(outcomes) * 1000:.1f} p95_ms={p95 * 1000:.1f}"
)
