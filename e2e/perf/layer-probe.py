#!/usr/bin/env python3
"""分层时延探针：对名单分页端点做固定请求集，输出逐请求耗时。

用途（PERF-VERIFY）：区分「纯查询 / API 处理 / 端到端」三组数据。
- 直连 API（BASE_URL=http://127.0.0.1:8000，在 api 容器内运行）→ API 处理耗时；
- 经 nginx+TLS（BASE_URL=https://localhost，在 WSL 宿主运行）→ 端到端耗时。

脚本只测量，不改阈值、不写业务数据。每个请求带唯一 X-Request-Id，
便于与 nginx access.log / api JSON 日志逐条对齐。

运行示例：
  python3 layer-probe.py --base-url https://localhost --insecure \
    --event-id <uuid> --pages 10 --rounds 20 --out out.json
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import ssl
import statistics
import sys
import time
import uuid
from urllib.parse import urlencode, urlparse


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[k]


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


def make_connection(base_url: str, insecure: bool) -> http.client.HTTPConnection:
    parsed = urlparse(base_url)
    if parsed.scheme == "https":
        ctx = ssl.create_default_context()
        if insecure:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        return http.client.HTTPSConnection(
            parsed.hostname, parsed.port or 443, timeout=30, context=ctx
        )
    return http.client.HTTPConnection(parsed.hostname, parsed.port or 80, timeout=30)


def request(
    conn: http.client.HTTPConnection,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
) -> tuple[int, dict[str, str], bytes, float]:
    started = time.perf_counter()
    conn.request(method, path, body=body, headers=headers or {})
    response = conn.getresponse()
    payload = response.read()
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    return response.status, dict(response.getheaders()), payload, elapsed_ms


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=os.environ.get("BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--api-prefix", default="/api/v1")
    parser.add_argument("--event-id", default=os.environ.get("EVENT_ID", ""))
    parser.add_argument("--user", default=os.environ.get("ADMIN_USER", "admin"))
    parser.add_argument("--password", default=os.environ.get("ADMIN_PASSWORD", ""))
    parser.add_argument("--pages", type=int, default=10)
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--page-size", type=int, default=50)
    parser.add_argument("--insecure", action="store_true")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    if not args.event_id or not args.password:
        print("需要 --event-id 与 --password（或 EVENT_ID / ADMIN_PASSWORD）", file=sys.stderr)
        return 2

    base = args.base_url.rstrip("/") + args.api_prefix.rstrip("/")
    conn = make_connection(args.base_url, args.insecure)

    login_body = json.dumps({"username": args.user, "password": args.password}).encode()
    status, _, payload, login_ms = request(
        conn,
        "POST",
        f"{base}/auth/login",
        headers={"Content-Type": "application/json"},
        body=login_body,
    )
    if status != 200:
        print(f"登录失败 HTTP {status}: {payload[:300]!r}", file=sys.stderr)
        return 3
    token = json.loads(payload)["data"]["access_token"]
    auth = {"Authorization": f"Bearer {token}"}

    prefix = uuid.uuid4().hex[:8]
    records: list[dict[str, object]] = []
    seq = 0
    for _ in range(args.rounds):
        for page in range(1, args.pages + 1):
            seq += 1
            rid = f"perfprobe-{prefix}-{seq:05d}"
            query = urlencode(
                {
                    "status": "active",
                    "page": page,
                    "page_size": args.page_size,
                }
            )
            status, headers, payload, elapsed_ms = request(
                conn,
                "GET",
                f"{base}/events/{args.event_id}/registrations?{query}",
                headers={**auth, "X-Request-Id": rid},
            )
            records.append(
                {
                    "request_id": rid,
                    "page": page,
                    "status": status,
                    "ms": round(elapsed_ms, 2),
                    "bytes": len(payload),
                    "content_length": headers.get("Content-Length"),
                }
            )

    durations = [float(r["ms"]) for r in records]
    errors = [r for r in records if r["status"] != 200]
    result = {
        "base_url": args.base_url,
        "event_id": args.event_id,
        "pages": args.pages,
        "rounds": args.rounds,
        "page_size": args.page_size,
        "request_count": len(records),
        "error_count": len(errors),
        "login_ms": round(login_ms, 2),
        "latency_ms": summarize(durations),
        "by_page_p95": {
            str(page): summarize(
                [float(r["ms"]) for r in records if r["page"] == page]
            )["p95"]
            for page in range(1, args.pages + 1)
        },
        "records": records,
    }
    print(json.dumps({k: v for k, v in result.items() if k != "records"}, indent=2))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
        print(f"written: {args.out}")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
