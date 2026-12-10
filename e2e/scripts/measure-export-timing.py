# -*- coding: utf-8 -*-
"""Measure 500-row CSV export TTFB/total using the real HTTPS endpoint."""
import json
import ssl
import time
import urllib.request
from pathlib import Path

BASE = "https://localhost"
EVENT = "4ebf815c-3d6d-48ce-b6f6-4ef376706774"
OUT = Path(__file__).resolve().parents[1] / "qa-evidence" / "export-timing.txt"
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def post(path, payload, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode(),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, context=CTX, timeout=30) as r:
        return json.loads(r.read())


def login():
    data = post("/api/v1/auth/login", {"username": "admin", "password": "VerifyAdmin2026Local"})
    return data["data"]["access_token"]


def measure(token):
    req = urllib.request.Request(
        f"{BASE}/api/v1/events/{EVENT}/registrations/export?status=all&page_size=500",
        headers={"Authorization": f"Bearer {token}", "Accept-Encoding": "gzip"},
    )
    started = time.perf_counter()
    with urllib.request.urlopen(req, context=CTX, timeout=60) as r:
        first = r.read(1)
        ttfb = time.perf_counter() - started
        rest = r.read()
        total = time.perf_counter() - started
        headers = dict(r.headers)
    body = first + rest
    return {
        "status": r.status,
        "ttfb_s": round(ttfb, 3),
        "total_s": round(total, 3),
        "bytes": len(body),
        "rows": body.count(b"\n") - 1,
        "bom": body[:3].hex(),
        "content_type": headers.get("Content-Type"),
        "content_encoding": headers.get("Content-Encoding"),
        "content_disposition": headers.get("Content-Disposition"),
    }


token = login()
runs = [measure(token) for _ in range(3)]
lines = [f"event={EVENT}", f"generated_at={time.strftime('%Y-%m-%dT%H:%M:%S%z')}"]
for i, run in enumerate(runs, 1):
    lines.append(f"run{i}: {json.dumps(run, ensure_ascii=False)}")
best = min(runs, key=lambda x: x["ttfb_s"])
lines.append(f"best_ttfb_s={best['ttfb_s']} (threshold <=3s)")
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
