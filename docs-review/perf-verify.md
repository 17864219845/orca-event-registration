# PERF-VERIFY 性能复测与分层定位报告

> 任务：`task_0fde4d404424` / dispatch `ctx_49519faa9a04`
> 执行人：PERF-VERIFY
> 日期：2026-12-02（Asia/Shanghai）
> 环境：WSL2 Ubuntu + Docker 29.9.0；`https://localhost`（自签证书，TLS 由 nginx 终止）
> 代码：`05c1415` + 工作区未提交的 `backend/`、`e2e/`、`frontend/`、`deploy/`；本轮在 `backend/` 做了 2 个模型文件的性能修复
> 边界：仅改 `backend/`（性能修复）、`docs-review/`、`e2e/perf/`（新增测量脚本）；未改 `frontend/`、`deploy/`、`docker-compose.yml`、`docs/`；未重启 WSL；未做 git 提交/切换。

---

## 1. 结论摘要

**直接回答完成标准：优化后，应用层 500 行名单分页 P95 为 88–90 ms，≤ 300 ms，达标。**

| 指标（5 VUs / 30 s / page_size=50，与 QA k6 参数一致） | 优化前 | 优化后 | 判定 |
| --- | --- | --- | --- |
| 端到端 P95（经 nginx + TLS，k6 `roster_page_duration`） | **331.7 / 350.9 ms**（QA k6 两轮） | **89.1 / 89.2 / 90.4 ms**（k6 三轮） | ≤300 ✅ |
| **API 处理 P95**（k6 `http_req_waiting`，即服务端处理） | **324.4 / 340.6 ms** | **88.3 / 88.3 / 89.5 ms** | ≤300 ✅ |
| 直连 api 容器 P95（无 nginx/TLS） | 367.3 ms | 84.7 ms | ≤300 ✅ |
| 纯查询 P95（PostgreSQL 实际执行） | 0.27 ms（count 0.14 ms） | 0.27 ms | 非瓶颈 |
| 吞吐 | 17.8–17.9 req/s | 83.3–89.0 req/s | 约 4.7× |
| 错误率 / checks | 0% / 100% | 0% / 100% | — |

三组数据的结论（优化后）：

1. **纯查询**：名单分页 SQL（count + page）执行时间约 **0.14 / 0.27 ms**，表仅 564 行，规划器选择 Seq Scan；`idx_registrations_event_status` 存在且被用于其他查询，查询层不是瓶颈。
2. **API 处理**：服务端耗时（k6 `http_req_waiting` 与 api JSON 日志 `duration_ms`）P95 约 **88–90 ms**；直连 api 容器（不经 nginx）P95 **84.7 ms**，与经 nginx 基本一致。
3. **端到端**：k6 经 nginx + TLS P95 **89–90 ms**；nginx access log 中 `request_time` 与 `upstream_response_time` 的 P95 完全相同、差值中位数 **0.0 ms**；TLS 握手平均 **0.005–0.007 ms**、最大 3.9 ms。**nginx/TLS/测试机网络不是超标原因。**

**优化前应用层确实超基线**（waiting P95 324–341 ms），根因是 ORM 集合关系的隐式 `lazy="selectin"` 级联：一次名单请求最多触发 17 条 SQL、加载整场 500 条报名及其 user/event，5 并发下把单进程事件循环压到约 300 ms。已做最小修复，详见 §7。

---

## 2. 环境与数据

| 项 | 值 |
| --- | --- |
| 站点 | `https://localhost`（自签证书，k6/curl 忽略校验）；`http://` 301 → HTTPS |
| 拓扑 | `web`(nginx) → `api`(uvicorn, workers=1) → `postgres`；api/postgres 仅容器网络 |
| 主机 | 8 vCPU / 19 GiB / D: SSD；**非 docs/08 §3.2 认证基线机** |
| 数据规模 | 用户 551、活动 64、报名 564；**低于基线 1800 / 4500 / 9000** |
| 压测活动 | `4ebf815c-3d6d-48ce-b6f6-4ef376706774`，`PERF-ROSTER-mx644f8sncuk`，容量 500，500 条有效报名（全部 checked_in） |
| k6 | 本机 **v0.54.0**（`~/tools/bin/k6`，go1.24.0 linux/amd64），与 QA 使用的版本一致 |
| 分页参数 | `status=active&page_size=50`，页 1–10，VUS=5，duration=30s（脚本默认值，未改阈值） |

### 2.1 关于 k6 运行方式

任务建议 `docker run --rm -i grafana/k6`。本机 Docker 镜像源（`docker.1ms.run`）拉取 `grafana/k6:0.54.0`
持续 **TLS handshake timeout / blob copy 失败**，多次重试（含 `docker.m.daocloud.io` 镜像）均无法取得镜像。
环境中已存在 **k6 v0.54.0 原生二进制**（QA 此前使用），因此用同一版本、同一脚本、同一参数在 WSL 内运行，
测量口径与 QA 一致。命令见 §3.1。镜像拉取失败属于测试环境基础设施问题，不影响应用结论。

---

## 3. 执行方式与命令

### 3.1 k6（正式口径）

```bash
cd /mnt/d/project/testmu/orca-event-registration
set -a && . ./.env && set +a
mkdir -p /tmp/k6after1 && cd /tmp/k6after1
K6_INSECURE_SKIP_TLS_VERIFY=true BASE_URL=https://localhost \
  EVENT_ID=4ebf815c-3d6d-48ce-b6f6-4ef376706774 \
  K6_ADMIN_PASSWORD="$ADMIN_INITIAL_PASSWORD" K6_EXPECTED_ROWS=500 K6_PAGE_SIZE=50 \
  "$HOME/tools/bin/k6" run \
  /mnt/d/project/testmu/orca-event-registration/e2e/perf/roster-500-pagination.js
```

脚本与阈值未改动（`p(95)<300`）。三轮汇总见 §4.3，原始输出与 summary JSON 见 §10。

### 3.2 分层探针

新增两个只测量、不写业务的脚本（`e2e/perf/`）：

- `layer-probe.py`：固定请求集（10 页 × 20 轮）串行探测，逐请求带 `X-Request-Id`。
- `concurrent-probe.py`：constant-VUs + keep-alive，等价 k6 的 5 VU 负载。

```bash
# 直连 api 容器（API 处理层）
docker compose exec -T -e ADMIN_PASSWORD=... -e EVENT_ID=<uuid> api \
  python - --base-url http://127.0.0.1:8000 --vus 5 --duration 30 < e2e/perf/concurrent-probe.py

# 经 nginx + TLS（端到端）
ADMIN_PASSWORD=... EVENT_ID=<uuid> python3 e2e/perf/concurrent-probe.py \
  --base-url https://localhost --insecure --vus 5 --duration 30

# 串行分层
... layer-probe.py --pages 10 --rounds 20 --out ...
```

### 3.3 纯查询

```bash
docker compose exec -T -e PGPASSWORD="$APP_DB_PASSWORD" postgres \
  psql -h 127.0.0.1 -U "$APP_DB_USER" -d "$POSTGRES_DB" \
  -c "EXPLAIN (ANALYZE, BUFFERS) SELECT count(*) FROM registrations
      WHERE event_id='4ebf815c-...' AND status IN ('registered','checked_in');" \
  -c "EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM registrations
      WHERE event_id='4ebf815c-...' AND status IN ('registered','checked_in')
      ORDER BY registered_at DESC NULLS FIRST, id ASC OFFSET 450 LIMIT 50;"
```

原始输出：`docs-review/perf-evidence/explain-analyze.txt`。

### 3.4 curl 建连分解

```bash
curl -sk -o /dev/null -w 'dns=%{time_namelookup} connect=%{time_connect} tls=%{time_appconnect} pretransfer=%{time_pretransfer} ttfb=%{time_starttransfer} total=%{time_total}\n' \
  -H "Authorization: Bearer $TOKEN" "$URL"
```

---

## 4. 优化后数据（2026-12-02 21:5x）

### 4.1 第一组：纯查询（PostgreSQL）

名单分页 SQL 与仓储实现一致（count 一条 + 分页一条）：

| 查询 | 计划 | Execution Time | Buffers |
| --- | --- | --- | --- |
| `count(*)` | Seq Scan on registrations (500 rows, 68 filtered) | **0.140 ms** | shared hit 11 |
| 分页 `ORDER BY registered_at DESC, id OFFSET 450 LIMIT 50` | Seq Scan + quicksort top-N | **0.269 ms** | shared hit 17 |

- 表 564 行、88 kB；`idx_registrations_event_status` 为 72 kB，`idx_scan=8613`（造数/其他查询在使用）。
- `SET enable_seqscan=off` 后走 `uq_registrations_event_user` 位图索引，执行 0.259 ms，证明索引可用。
- **分页查询本身 < 0.3 ms，与 300 ms 基线相差三个数量级，不是瓶颈。**

### 4.2 第二组：API 处理耗时（不经 nginx）

k6 `http_req_waiting`（服务端等待/处理）与直连 api 容器探针：

| 轮次 | 指标 | avg | p50 | p90 | P95 | P99 | max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| k6 run1 | waiting | 57.2 | 54.6 | 73.6 | **88.3** | 100.2 | 152.3 |
| k6 run2 | waiting | 58.0 | 55.4 | 74.8 | **88.3** | 101.2 | 141.0 |
| k6 run3 | waiting | 58.3 | 55.7 | 74.5 | **89.5** | 100.5 | 119.0 |
| 直连 api 探针 | roster 请求 | 56.1 | 53.3 | 74.4 | **84.7** | 103.0 | 150.8 |
| api JSON 日志 `duration_ms` | 与直连探针同一批 2669 请求 | — | 50.7 | — | **81.2** | 97.8 | 147.6 |

（单位 ms。k6 与探针均为 5 VUs、30 s、page_size=50。）

**API 处理 P95 约 81–90 ms，≤ 300 ms。**

### 4.3 第三组：端到端（nginx + TLS）

k6 正式脚本三轮（`roster_page_duration`，与阈值 `p(95)<300` 判定）：

| 轮次 | 请求数 | 吞吐 | checks | 错误率 | avg | p50(med) | p90 | **P95** | P99 | max | 阈值 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| run1 | 2557 | 84.81 rps | 17860/17860 (100%) | 0.00% | 58.4 | 55.4 | 74.9 | **89.1** | 101.7 | 153.2 | ✅ |
| run2 | 2523 | 83.57 rps | 17622/17622 (100%) | 0.00% | 59.2 | 56.3 | 76.3 | **89.2** | 102.0 | 142.6 | ✅ |
| run3 | 2512 | 83.29 rps | 17545/17545 (100%) | 0.00% | 59.4 | 56.6 | 76.7 | **90.4** | 101.7 | 119.9 | ✅ |

> 吞吐取自 summary JSON 的 `http_reqs.rate`。同参数下的探针：直连 api 89.0 req/s、
> 经 nginx 端到端 85.9 req/s；优化后取值范围 83.3–89.0 req/s。
> checks 数量包含 setup/登录与每页行数断言，故约为请求数的 7 倍。

k6 自身的分层指标（三轮）：

| 指标 | avg | P95 | max | 说明 |
| --- | --- | --- | --- | --- |
| `http_req_waiting`（服务端处理） | 57–58 ms | 88.3–89.5 ms | 152 ms | 与 roster P95 几乎相同 |
| `http_req_receiving`（读响应体） | 1.0–1.1 ms | 2.2–2.3 ms | 39.8 ms | 23 KB JSON |
| `http_req_tls_handshaking` | 0.005–0.007 ms | — | 3.9 ms | 仅首请求握手 |
| `http_req_connecting` | ≈0.0003 ms | — | 0.44 ms | keep-alive |

**nginx 侧独立校验**（按 `X-Request-Id` 与三轮探针逐条匹配，2575/2573/2573 条全部命中）：

| 轮次 | upstream `upstream_response_time` P95 | 端到端 `request_time` P95 | 差值中位数 |
| --- | --- | --- | --- |
| 探针 after-1 | 85.0 ms | 85.0 ms | **0.0 ms** |
| 探针 after-2 | 86.0 ms | 86.0 ms | **0.0 ms** |
| 探针 after-3 | 86.0 ms | 86.0 ms | **0.0 ms** |

curl 冷连接（5 次）：DNS ≈ 0.000016 s，TCP connect ≈ 0.00013 s，TLS ≈ 0.0031–0.0037 s，
TTFB ≈ 0.0495–0.0533 s，total ≈ 0.0496–0.0534 s。**建连 + TLS 合计约 3.3 ms。**

---

## 5. 优化前数据

### 5.1 QA 归档的 k6 两轮（同脚本、同参数）

| 轮次 | 请求数 | 吞吐 | checks | 错误率 | avg | p90 | **P95** | P99 | max | waiting P95 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `roster-500-run1.json` | 546 | 17.89 rps | 3783/3783 | 0% | 278.6 | 313.2 | **331.7** | 367.0 | 542.1 | **324.4** |
| `roster-500-run2.json` | 543 | 17.81 rps | 3762/3762 | 0% | 279.9 | 316.3 | **350.9** | 392.0 | 479.2 | **340.6** |

（`e2e/k6-results/`；单位 ms。两轮均触发 `p(95)<300` 阈值失败。）

### 5.2 本轮复现（优化前，同一负载）

| 负载 | 请求数 | 吞吐 | avg | p50 | p90 | P95 | P99 | max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 端到端 5 VU（探针，原始数据已归档） | 494 | 16.53 rps | 301.9 | 297.8 | 344.6 | **378.3** | 417.0 | 494.0 |
| 直连 api 5 VU（控制台输出；容器重建后 /tmp 原始文件丢失） | 498 | 16.72 rps | 298.5 | 294.9 | 338.2 | **367.3** | 414.5 | 581.3 |
| 串行直连（10 页 × 20 轮） | 200 | — | 60.3 | 48.5 | 105.7 | **106.8** | 111.3 | 115.2 |
| 串行端到端（10 页 × 20 轮） | 200 | — | 61.7 | 49.4 | 107.1 | **107.9** | 111.0 | 114.7 |

nginx 侧对优化前探针的匹配：upstream P95 **378.0 ms**、request P95 **378.0 ms**、差值中位数 **0.0 ms**。

> 优化前即使串行也已出现明显周期性尖峰（每约 4–5 个请求一次约 105 ms），5 并发时被放大到约 300 ms。
> 优化前直连/端到端几乎相同，说明慢在 API 进程内部。

---

## 6. 根因定位

### 6.1 分层排除

| 层 | 证据 | 结论 |
| --- | --- | --- |
| PostgreSQL | EXPLAIN ANALYZE：count 0.14 ms、page 0.27 ms | 排除 |
| 网络/TLS | nginx `request_time == upstream_response_time`（差值中位 0 ms）；TLS 握手 ~3 ms | 排除 |
| nginx | upstream P95 = request P95，三轮均如此 | 排除 |
| API 处理 | waiting P95 324–341 ms（前）/ 88–90 ms（后） | **根因层** |

### 6.2 API 内部根因：ORM 集合关系隐式 `selectin` 级联

`Registration.event`、`Event.category`、`Event.organizer`、`Registration.user` 等**单值关系**设为
`lazy="selectin"` 是合理的；但 **集合关系**也被设为 `lazy="selectin"`：

- `Event.registrations`（整场 500 条报名）
- `User.events`（该用户全部活动）
- `User.registrations`（该用户全部报名）

于是加载 1 个 Event 会级联加载 500 条 Registration，每条再加载 user/event/category/organizer，
User 又再加载其 events/registrations。用 SQLAlchemy `before_cursor_execute` 对同一请求计数：

| 调用 | 优化前 SQL 条数 | 优化后 SQL 条数 |
| --- | --- | --- |
| `users.get`（鉴权主体） | 7 | **1** |
| `events.get`（名单权限校验） | 7 | **3** |
| `list_registrations`（完整服务调用） | 17 | **10** |

在 5 并发下，每个请求都要构造上千个 ORM 对象，单进程 uvicorn 事件循环被 CPU/GC 占满，
吞吐从约 89 req/s 降到约 17 req/s，延迟升到约 300 ms。

### 6.3 为什么串行也有周期性尖峰

串行时每约 4–5 个请求出现一次约 105 ms（其余约 48 ms）；healthz 同连接串行稳定 0.6 ms，
raw asyncpg 两条查询 0.9 ms，仓储层 `repo.list` 稳定 9.5 ms。尖峰只在走完整 ORM 关系图时出现，
与大量对象的分配/回收一致。移除集合 selectin 后，串行 P95 从 106.8 ms 降到 13.4 ms，尖峰基本消失。

---

## 7. 优化内容（仅 `backend/`）

### 7.1 改动

| 文件 | 改动 |
| --- | --- |
| `backend/app/models/event.py` | `Event.registrations`：`lazy="selectin"` → `lazy="raise"` |
| `backend/app/models/user.py` | `User.events`、`User.registrations`：`lazy="selectin"` → `lazy="raise"` |

保留单值关系的 `selectin`（`Registration.user/event/checked_in_by_user`、`Event.category/organizer`），
因为序列化与权限代码会读取它们。集合关系在业务代码中**从未被读取**（全仓 grep 确认；需要时应显式
loader option），改为 `lazy="raise"` 可防止将来误用导致隐式大查询。

### 7.2 为什么不是改 SQL / 加索引

- 查询执行 0.27 ms，索引已存在且有效；加索引不会改善 300 ms 量级的问题。
- count + 分页是两条必要查询，没有 N+1 到行级（`selectin` 已是批量），主要浪费在集合级联。
- 未改任何阈值、断言或基线文档。

### 7.3 前后对比（同一活动、同一负载）

| 指标 | 前 | 后 | 变化 |
| --- | --- | --- | --- |
| k6 端到端 P95 | 331.7 / 350.9 ms | 89.1 / 89.2 / 90.4 ms | −73%～−75% |
| k6 waiting P95 | 324.4 / 340.6 ms | 88.3 / 88.3 / 89.5 ms | −73% |
| 5 VU 吞吐 | 17.8–17.9 req/s | 83.3–89.0 req/s | ≈4.7× |
| 串行 API P95 | 106.8 ms | 13.4 ms | −87% |
| 单请求 SQL 条数 | 17 | 10 | −41% |
| 错误率 / checks | 0% / 100% | 0% / 100% | 不变 |

---

## 8. 回归验证

重建 api 镜像/容器（复用本地 `DATA_ROOT/api-build` 构建上下文，依赖层命中缓存；未改 compose 文件）：

```bash
rsync -a --delete backend/app/ "$DATA_ROOT/api-build/app/"
docker build -f "$DATA_ROOT/Dockerfile.api.local" -t event-registration-api:1.0.0 "$DATA_ROOT/api-build"
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --no-deps --force-recreate api
```

| 检查 | 结果 |
| --- | --- |
| `uv sync --frozen` | OK（50 packages） |
| `uv run ruff check .` | All checks passed |
| `uv run mypy app` | Success: no issues found in 57 source files |
| `uv run pytest` | **198 passed** |
| Playwright E2E | **3/3 passed**（创建活动/报名/取消/重报/签到/导出/审计，10.4 s） |
| 权限矩阵 | **91/91 passed**（含转移组织者 200、participant 403） |
| 组织者转移写路径 | `PATCH /admin/events/{id}/organizer` → 200（`lazy="raise"` 下 back_populates 赋值 + flush 正常；已有 ORM 级 flush 验证） |
| roster 功能校验 | k6 每轮 17k+ checks 全通过；`meta.total=500`、每页行数/字段正确 |

> 说明：为验证写路径，测试中把 1 个 E2E 临时活动（`534d7a49…`）的组织者转移给了 `e2e_organizer`；
> 这是测试数据，不影响产品代码与验收。500 人压测活动仍由 admin 持有。

---

## 9. 剩余风险与建议

1. **仍未在认证基线机执行**：本机 8C/19GiB，数据 551/64/564，远低于 docs/08 §3.2 的 4C/8G 与 1800/4500/9000。
   本轮结论是「应用层实现不再因 ORM 放大而超标」，**不能替代基线机正式性能验收**；上线前须按基线机/数据重跑 k6。
2. **数据分布**：500 行全部 `checked_in`，`status=active` 命中 500 行；基线数据下其他活动/用户的分布不同，
   但名单查询均带 `event_id` 前缀，规模增长到 9000 行报名时单场仍 ≤500，查询计划预计仍为毫秒级。
3. **k6 运行方式**：`grafana/k6` Docker 镜像因镜像源 TLS 超时无法拉取，本轮使用本机同版本 v0.54.0 二进制；
   两者协议/脚本一致，但建议在基线机用镜像方式复核并归档。
4. **`lazy="raise"` 的约束**：后续新代码若需要 `User.events/registrations` 或 `Event.registrations`，
   必须显式 `selectinload(...)`，否则会立即抛错（这是有意的保护）。现有业务路径已由 198 单测 + 3 E2E + 91 权限断言覆盖。
5. **单进程 uvicorn**：当前 `--workers 1`。优化后 5 VU 已达标；若未来并发显著提高，可评估多 worker/多实例，
   但本轮未改部署形态（边界内）。
6. **冷启动首轮**：本轮 k6 前已充分预热（setup 登录 + 首屏校验 + 探针预热）。冷缓存首轮未单独归档；
   QA 曾观察冷启动约 350 ms，建议基线机验收时保留 cold/warm 两轮记录。

---

## 10. 证据索引

| 内容 | 路径 |
| --- | --- |
| k6 after run1/2/3 summary JSON | `docs-review/perf-evidence/roster-k6-after-run{1,2,3}.json` |
| k6 after run2/3 stdout（run1 指标见 JSON） | `docs-review/perf-evidence/roster-k6-after-run{2,3}.log` |
| k6 before（QA 归档） | `e2e/k6-results/roster-500-run1.json`、`roster-500-run2.json` |
| EXPLAIN ANALYZE 原始输出 | `docs-review/perf-evidence/explain-analyze.txt` |
| 分层定位原始记录（SQL 条数、nginx 对比、curl 建连） | `docs-review/perf-evidence/layered-notes.txt` |
| 串行直连探针 前/后 | `docs-review/perf-evidence/api-probe.json`、`api-probe-after.json` |
| 串行端到端探针 前/后 | `docs-review/perf-evidence/e2e-probe.json`、`e2e-probe-after.json` |
| 5 VU 端到端探针 前/后 | `docs-review/perf-evidence/conc-e2e-0.json`、`conc-e2e-after-{1,2,3}.json` |
| 5 VU 直连探针 后 | `docs-review/perf-evidence/conc-api-after.json` |
| 测量脚本 | `e2e/perf/layer-probe.py`、`e2e/perf/concurrent-probe.py` |
| 既有 k6 脚本（未改） | `e2e/perf/roster-500-pagination.js` |

---

## 11. 结论

- **应用层 500 行名单分页 P95（优化后）= 88–90 ms（k6 waiting），≤ 300 ms，达标。**
- 端到端 P95 = 89–90 ms；nginx/TLS 贡献 < 1 ms（中位差 0 ms，握手约 3 ms 仅首请求）。
- 优化前应用层 P95 = 324–341 ms，超标；根因是集合关系 `lazy="selectin"` 级联，已在 `backend/` 做最小修复。
- 功能与权限回归全绿；但**仍须在认证基线机与基线数据规模上重跑性能验收**，本轮数据仅证明应用实现已消除放大效应。
