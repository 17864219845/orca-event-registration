#!/usr/bin/env python3
"""并发名单探针（k6 不可用时的等价负载）：constant-VUs + keep-alive。

每个线程等价于一个 k6 VU：循环请求名单分页端点直到时长结束。
输出 p50/p90/p95/p99、错误率与吞吐，并保留逐请求 request_id 供日志对账。

只测量，不改阈值、不写业务数据。

  python3 concurrent-probe.py --base-url https://localhost --insecure \
    --event-id <uuid> --vus 5 --duration 30 --out conc.json
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import ssl
import statistics
import sys
import threading
import time
import uuid
from urllib.parse import urlencode, urlparse


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, int(round(pct / 100 * (len(ordered) - 1)))))]


def summarize(values: list[float]) -> dict[str, float]:
    return {
        "n": len(values),
        "avg": round(statistics.fmean(values), 2) if values else 0.0,
        "min": round(min(values), 2) if values else 0.0,
        "p50": round(percentile(values, 50), 2),
        "p90": round(percentile(values, 90), 2),
        "p95": round(percentile(values, 95), 2),
        "p99": round(percentile(values, 99), 2),
        "max": round(max(values), 2) if values else 0.0,
    }


def new_connection(base_url: str, insecure: bool) -> http.client.HTTPConnection:
    parsed = urlparse(base_url)
    if parsed.scheme == "https":
        ctx = ssl.create_default_context()
        if insecure:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        return http.client.HTTPSConnection(parsed.hostname, parsed.port or 443, timeout=30, context=ctx)
    return http.client.HTTPConnection(parsed.hostname, parsed.port or 80, timeout=30)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=os.environ.get("BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--api-prefix", default="/api/v1")
    parser.add_argument("--event-id", default=os.environ.get("EVENT_ID", ""))
    parser.add_argument("--user", default=os.environ.get("ADMIN_USER", "admin"))
    parser.add_argument("--password", default=os.environ.get("ADMIN_PASSWORD", ""))
    parser.add_argument("--vus", type=int, default=5)
    parser.add_argument("--duration", type=int, default=30)
    parser.add_argument("--page-size", type=int, default=50)
    parser.add_argument("--pages", type=int, default=10)
    parser.add_argument("--insecure", action="store_true")
    parser.add_argument("--out", default="")
    parser.add_argument("--label", default="")
    args = parser.parse_args()

    if not args.event_id or not args.password:
        print("需要 --event-id 与 --password", file=sys.stderr)
        return 2

    base = args.base_url.rstrip("/") + args.api_prefix.rstrip("/")
    parsed = urlparse(args.base_url)
    login_conn = new_connection(args.base_url, args.insecure)
    login_body = json.dumps({"username": args.user, "password": args.password}).encode()
    login_conn.request(
        "POST",
        f"{base}/auth/login",
        body=login_body,
        headers={"Content-Type": "application/json"},
    )
    login_response = login_conn.getresponse()
    login_payload = login_response.read()
    login_conn.close()
    if login_response.status != 200:
        print(f"登录失败 HTTP {login_response.status}: {login_payload[:300]!r}", file=sys.stderr)
        return 3
    token = json.loads(login_payload)["data"]["access_token"]
    auth = {"Authorization": f"Bearer {token}", "Connection": "keep-alive"}

    prefix = uuid.uuid4().hex[:8]
    records: list[dict[str, object]] = []
    lock = threading.Lock()
    stop_at = time.monotonic() + args.duration
    errors = [0]
    seq = [0]

    def worker(worker_id: int) -> None:
        conn = new_connection(args.base_url, args.insecure)
        local = []
        local_errors = 0
        page = worker_id % args.pages + 1
        try:
            while time.monotonic() < stop_at:
                with lock:
                    seq[0] += 1
                    rid = f"perfconc-{prefix}-{seq[0]:06d}"
                query = urlencode({"status": "active", "page": page, "page_size": args.page_size})
                started = time.perf_counter()
                try:
                    conn.request(
                        "GET",
                        f"{base}/events/{args.event_id}/registrations?{query}",
                        headers={**auth, "X-Request-Id": rid},
                    )
                    response = conn.getresponse()
                    payload = response.read()
                    status = response.status
                except Exception as exc:  # noqa: BLE001 - 探针记录失败而不是中断
                    status = 0
                    payload = str(exc).encode()
                elapsed = (time.perf_counter() - started) * 1000.0
                if status != 200:
                    local_errors += 1
                local.append(
                    {
                        "request_id": rid,
                        "worker": worker_id,
                        "page": page,
                        "status": status,
                        "ms": round(elapsed, 2),
                        "bytes": len(payload),
                    }
                )
                page = page % args.pages + 1
        finally:
            conn.close()
            with lock:
                records.extend(local)
                errors[0] += local_errors

    # 预热：每个 VU 先交握并跑一次，再计时（与 k6 首迭代近似）。
    warm_conn = new_connection(args.base_url, args.insecure)
    for page in range(1, min(args.pages, args.vus) + 1):
        warm_conn.request(
            "GET",
            f"{base}/events/{args.event_id}/registrations?"
            + urlencode({"status": "active", "page": page, "page_size": args.page_size}),
            headers=auth,
        )
        warm_conn.getresponse().read()
    warm_conn.close()

    threads = [threading.Thread(target=worker, args=(i + 1,), daemon=True) for i in range(args.vus)]
    started_at = time.monotonic()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    wall = time.monotonic() - started_at

    durations = [float(r["ms"]) for r in records]
    result = {
        "label": args.label,
        "base_url": args.base_url,
        "event_id": args.event_id,
        "vus": args.vus,
        "duration_target_s": args.duration,
        "wall_s": round(wall, 2),
        "page_size": args.page_size,
        "request_count": len(records),
        "error_count": errors[0],
        "error_rate": round(errors[0] / len(records), 4) if records else 1.0,
        "throughput_rps": round(len(records) / wall, 2) if wall else 0.0,
        "latency_ms": summarize(durations),
    }
    print(json.dumps(result, indent=2))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump({**result, "records": records}, handle, ensure_ascii=False, indent=2)
        print(f"written: {args.out}")
    return 0 if errors[0] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
