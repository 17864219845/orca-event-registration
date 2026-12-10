#!/usr/bin/env bash
# 在 WSL 内测量 500 行 CSV 导出的 TTFB（与 k6 同网络路径）。
set -euo pipefail
BASE=https://localhost
EVENT=4ebf815c-3d6d-48ce-b6f6-4ef376706774
TOKEN=$(curl -sk -X POST "$BASE/api/v1/auth/login" \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"VerifyAdmin2026Local"}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["data"]["access_token"])')
for i in 1 2 3; do
  curl -sk -o /tmp/roster500.csv \
    -w "run$i status=%{http_code} ttfb=%{time_starttransfer}s total=%{time_total}s size=%{size_download}\n" \
    -H "Authorization: Bearer $TOKEN" \
    "$BASE/api/v1/events/$EVENT/registrations/export?status=all&page_size=500"
done
printf 'bom='; head -c 3 /tmp/roster500.csv | xxd -p
printf 'lines='; wc -l < /tmp/roster500.csv
curl -sk -D - -o /dev/null -H "Authorization: Bearer $TOKEN" \
  "$BASE/api/v1/events/$EVENT/registrations/export?status=all" | grep -Ei 'content-type|content-encoding|content-disposition'
