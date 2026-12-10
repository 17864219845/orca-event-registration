# -*- coding: utf-8 -*-
"""Fill docs-review/acceptance-checklist.md with QA-RUN evidence (idempotent)."""
import re
from pathlib import Path

path = Path(__file__).resolve().parents[2] / "docs-review" / "acceptance-checklist.md"
text = path.read_text(encoding="utf-8")

STATUS = {
    # 1. 配置与密钥
    "1.1": ("未通过", "stat 输出 777（/mnt/d DrvFs 无法保留 600）；生产须在 Linux 原生盘设置 600"),
    "1.2": ("通过", "git check-ignore .gitignore:23；git ls-files .env 为 0 行"),
    "1.3": ("通过", "SECRET_KEY 长度 56，与示例值不同"),
    "1.4": ("通过", "3 个密码均非空且互不相同（值不落盘）"),
    "1.5": ("通过", "DATABASE_URL 内用户/密码/库名与 .env 变量一致"),
    "1.6": ("通过", "API/WEB_IMAGE_TAG=1.0.0；migrate/seed 复用 API 镜像"),
    "1.7": ("通过", "ADMIN_INITIAL_PASSWORD 长度 20"),
    "1.8": ("通过", "fullchain 644 nginx:nginx；privkey 600 nginx:nginx（容器内 UID 101）"),
    "1.9": ("通过", "docker compose config 退出 0"),
    "1.10": ("未通过", "ADMIN_INITIAL_PASSWORD 仍在 .env；初始密码登录 200（本地验证环境未改密/未移除变量）"),
    # 2. Compose
    "2.1": ("通过", "postgres/api/web 均 healthy；migrate/seed exit 0（deploy-verify §4）"),
    "2.2": ("通过", "event-registration-postgres-1 healthy（qa-evidence/ops-checks3.txt）"),
    "2.3": ("通过", "api healthy；GET /healthz 200 status=ok"),
    "2.4": ("通过", "web healthy；GET /readyz 200 db=ok"),
    "2.5": ("通过", "web 8443→0.0.0.0:443；api/postgres 输出 :0"),
    "2.6": ("通过", "HTTP /events 301，Location https://localhost/events"),
    "2.7": ("未通过", "api uid=1001；web uid=0(root)，本地 nginx 降级 D3；生产须用 unprivileged 镜像"),
    "2.8": ("通过", "ReadonlyRootfs=true；SecurityOpt 含 no-new-privileges"),
    "2.9": ("通过", "web/api/postgres 均 unless-stopped"),
    "2.10": ("通过", "systemctl is-enabled docker=enabled，is-active=active"),
    "2.11": ("不适用", "任务禁止重启 WSL，未执行重启演练"),
    "2.12": ("通过", "json-file max-size=10m max-file=5；deploy/nginx/logrotate.conf 存在"),
    "2.13": ("不适用", "WSL 本地环境无生产宿主防火墙/网络边界，未执行"),
    "2.14": ("不适用", "WSL 本地环境无 SSH 服务，未执行"),
    # 3. 迁移与种子
    "3.1": ("通过", "migrate exit 0；alembic current=0001_initial=head"),
    "3.2": ("通过", "alembic heads 仅 0001_initial"),
    "3.3": ("通过", "post-migrate-grants.sql 退出 0（COMMIT，可重复执行）"),
    "3.4": ("通过", "首次 seed users+1 categories+3（deploy-verify §4）"),
    "3.5": ("通过", "再次 seed users+0 categories+0；管理员登录仍 200"),
    "3.6": ("通过", "categories 含 培训/会议/文体活动（另有测试分类）"),
    "3.7": ("通过", "app 删 audit 被拒；ops 可删 audit、查 users 被拒（deploy-verify §7.3）"),
    "3.8": ("不适用", "未执行备份恢复演练（见 §10）"),
    # 4. 冒烟与安全
    "4.1": ("通过", "POST /auth/login 200，user.role=admin"),
    "4.2": ("通过", "详情页三视口截图；API start_at=2026-12-05T20:29:18+08:00"),
    "4.3": ("通过", "E2E-1 通过（创建→发布 published）"),
    "4.4": ("通过", "E2E-1 报名 201；重复报名 409 REGISTRATION_DUPLICATED（deploy-verify）"),
    "4.5": ("通过", "E2E-2 签到后统计 0→1；375 手机卡片实际签到成功"),
    "4.6": ("通过", "E2E-2 CSV 7 列、行数=meta.total；500 行导出 253ms"),
    "4.7": ("通过", "/openapi.json /docs /redoc 均返回 SPA index，无 openapi/swagger/FastAPI 内容"),
    "4.8": ("通过", "HSTS、nosniff、DENY、Referrer-Policy、CSP 均存在"),
    "4.9": ("通过", "TLS1.0/1.1 服务端 alert protocol version；TLS1.2/1.3 握手成功"),
    "4.10": ("通过", "PUT /api/v1/events 返回 405"),
    "4.11": ("通过", "/events/<id> 与 /manage/events/<id>/registrations 均 200 index"),
    "4.12": ("通过", "qa-rid-1796216344307 同时出现在响应头、Nginx 日志、API 日志、audit_logs"),
    "4.13": ("通过", "独立账号 401×5 后第 6 次 429 RATE_LIMITED，Retry-After=60"),
    "4.14": ("通过", "独立组织者 200×5 后第 6 次 429，Retry-After=60"),
    "4.15": ("通过", "无 Content-Encoding；text/csv; charset=utf-8；BOM efbbbf；7 列表头"),
    "4.16": ("未通过", "本地管理员仍使用初始密码，登录 200；上线前必须改密并移除变量"),
    "4.17": ("通过", "index Cache-Control no-cache；assets max-age=31536000, immutable"),
    # 5. E2E
    "5.1": ("通过", "npm install 已完成；package-lock.json 与 node_modules 存在"),
    "5.2": ("通过", "npx playwright test --list：3 tests in 3 files"),
    "5.3": ("通过", "Playwright 1.65.1 / Chromium 1255 已安装并成功执行"),
    "5.4": ("通过", "E2E-1 1 passed（全量运行）"),
    "5.5": ("通过", "E2E-2 1 passed；CSV 7 列、行数=meta.total"),
    "5.6": ("未通过", "E2E-3 超时于审计页“查询”点击：日期区间控件覆盖按钮；见缺陷 D-QA-01"),
    "5.7": ("未通过", "全量运行 2 passed / 1 failed（25.9s，e2e/qa-evidence/e2e-full-run.txt）"),
    "5.8": ("通过", "test-results/.../test-failed-1.png、trace.zip、error-context.md 齐全"),
    "5.9": ("通过", "用例使用唯一后缀；测试数据保留在本地库，可重复执行"),
    # 6. 性能（按检查单注记：非基线机一律不得勾选）
    "6.1": ("未通过", "本机 8 vCPU/19GiB/D: SSD；非认证基线测试机（不具备验收资格）"),
    "6.2": ("未通过", "仅 1 场 500 人活动；用户/活动/报名数远低于 1800/4500/9000"),
    "6.3": ("通过（仅本地参考）", "success 1 / full 29 / unexpected 0；active=1<=capacity=1；不计入验收"),
    "6.4": ("未通过", "warm registration_duration P95=294.9ms（通过）；cold P95=350.0ms（失败），波动大"),
    "6.5": ("通过（仅本地参考）", "500 行可翻页；checks 3783/3762 全通过；不计入验收"),
    "6.6": ("未通过", "roster_page_duration P95=331.7ms / 350.9ms，均 >300ms"),
    "6.7": ("通过（仅本地参考）", "500 行导出=meta.total=500；registered/checked_in/cancelled/all/q 均一致"),
    "6.8": ("通过（仅本地参考）", "500 行导出 253ms（≤3s）"),
    "6.9": ("未执行", "未采集首屏 Performance trace"),
    "6.10": ("未执行", "需活动当天多人多设备实测，本地无法替代"),
    "6.11": ("通过（仅本地参考）", "http_req_failed rate=0；409 计为预期，不计错误"),
    "6.12": ("通过", "e2e/k6-results/*.json 与执行时间已留档"),
    # 8. CSV
    "8.1": ("未通过", "Content-Disposition=event-<id8>-registrations-<date>.csv；含日期与 .csv，不含活动标题"),
    "8.2": ("通过", "head -c3 = efbbbf"),
    "8.3": ("通过", "表头 7 列完全一致"),
    "8.4": ("通过", "500 行数据行 = meta.total 500（event 4ebf815c-3d6d-48ce-b6f6-4ef376706774）"),
    "8.5": ("通过", "all 3/3、registered 1/1、checked_in 1/1、cancelled 1/1、q 1/1"),
    "8.6": ("通过", "已签到行：已签到 / 21:03 / 实际操作组织者显示名"),
    "8.7": ("通过", "未签到行：已报名 / 签到时间空 / 签到人空"),
    "8.8": ("通过", "显示名 '=1+1，单元格前置单引号，Excel 不执行公式"),
    "8.9": ("未执行", "无 Excel/WPS GUI；已验证 UTF-8 BOM 与 CSV 解析不乱码"),
    "8.10": ("通过", "取消活动后仍可导出，1 行 = meta.total 1"),
    "8.11": ("通过", "audit action=registration.export，resource=活动 ID，detail 含 q/rows/status"),
    # 9. 响应式
    "9.1": ("通过", "375 登录/列表/详情/我的报名截图；scrollWidth=clientWidth=375"),
    "9.2": ("通过", "375 我的报名取消成功，toast 已取消报名；截图 375-my-registrations-cancel.png"),
    "9.3": ("通过", "375 卡片签到按钮可见并实际签到成功，卡片显示已签到"),
    "9.4": ("通过", "375 导出按钮可见，下载 CSV 240B 成功"),
    "9.5": ("通过", "768 名单截图；签到/导出可见；无横向溢出；与 375 共用签到处理"),
    "9.6": ("通过", "1440 六个关键页截图，无横向溢出"),
    "9.7": ("通过", "375 菜单按钮打开抽屉并跳转 /manage/events"),
    "9.8": ("通过", "375/768 超长标题与地点，无横向溢出，标题可读"),
    "9.9": ("通过", "空状态/403/404/网络错误均有明确提示，截图齐全"),
    "9.10": ("通过", "Tab：用户名→密码→提交；Enter 键盘完成登录"),
    # 10. 备份恢复
    "10.1": ("不适用", "本地验证环境未配置备份/异地存储，未执行"),
    "10.2": ("不适用", "同上，未执行"),
    "10.3": ("不适用", "同上，未执行"),
    "10.4": ("不适用", "无 BACKUP_REMOTE，未执行"),
    "10.5": ("不适用", "未部署备份 timer，未执行"),
    "10.6": ("不适用", "未部署备份 timer，未执行"),
    "10.7": ("不适用", "无告警通道，未执行"),
    "10.8": ("不适用", "未执行恢复演练（会覆盖本地库）"),
    "10.9": ("不适用", "未执行恢复演练"),
    "10.10": ("不适用", "未执行恢复演练"),
    "10.11": ("不适用", "无定时备份，无法验证 RPO"),
    "10.12": ("不适用", "无上一版本镜像/升级前备份，未执行"),
    "10.13": ("不适用", "未执行恢复演练"),
    # 11. 监控
    "11.1": ("不适用", "本地无外部监控系统，未配置"),
    "11.2": ("不适用", "未接入告警通道，未执行"),
    "11.3": ("不适用", "未部署日志统计任务"),
    "11.4": ("不适用", "未接入告警通道，未执行"),
    "11.5": ("不适用", "未部署日志回放任务"),
    "11.6": ("不适用", "无上线后统计窗口"),
    "11.7": ("不适用", "无宿主机监控"),
    "11.8": ("不适用", "无备份告警"),
    "11.9": ("不适用", "无登录 429 告警规则"),
    "11.10": ("不适用", "无证书临期告警"),
    "11.11": ("不适用", "无值班告警通道"),
    "11.12": ("通过", "API JSON 日志含 ts/level/request_id/user_id/method/path/status/duration_ms/error_code"),
    "11.13": ("通过", "见 4.12，响应头/Nginx/API/审计四值一致"),
    # 12. 升级回滚
    "12.1": ("不适用", "无升级前备份，未执行"),
    "12.2": ("不适用", "无新 tag 迁移演练"),
    "12.3": ("不适用", "无升级冒烟演练"),
    "12.4": ("不适用", "无上一版本 web 镜像"),
    "12.5": ("不适用", "无上一 revision，未执行 downgrade"),
    "12.6": ("不适用", "未执行完整版本回滚"),
    "12.7": ("不适用", "无回滚记录"),
    "12.8": ("不适用", "未执行失败路径演练"),
    "12.9": ("不适用", "本地仅 1.0.0 镜像，无旧版本"),
    # 13. 上线后
    "13.1": ("未执行", "无生产 24h 观测"),
    "13.2": ("未执行", "无生产 24h 观测"),
    "13.3": ("未执行", "无生产 24h 观测"),
    "13.4": ("未执行", "无生产备份任务"),
    "13.5": ("未执行", "无生产告警通道"),
    "13.6": ("未执行", "无生产 24h 观测"),
    "13.7": ("未执行", "无生产证书监控"),
    "13.8": ("未执行", "未收集真实用户反馈"),
    "13.9": ("未执行", "未进行上线后评审"),
    "13.10": ("未执行", "无生产 24h 运行数据"),
}

lines = text.splitlines()
out = []
for line in lines:
    m = re.match(r"^\|\s*(\d+\.\d+)\s*\|", line)
    if m and m.group(1) in STATUS:
        parts = re.split(r"(?<!\\)\|", line)
        if len(parts) >= 7:
            status, evidence = STATUS[m.group(1)]
            parts[5] = f" 【{status}】{evidence} "
            parts[6] = " [x] " if status == "通过" else " [ ] "
            line = "|".join(parts)
    out.append(line)

text = "\n".join(out) + "\n"

# 7. 权限矩阵表：把 7.1–7.20 的“实测”列填为“通过”
def fill_matrix(match):
    row = match.group(0)
    parts = row.split("|")
    # 仅底部“用例/实测”汇总表（6 列）需要填；上方 7 列期望矩阵保持原样。
    if len(parts) != 8:
        return row
    for i, cell in enumerate(parts):
        if re.fullmatch(r"\s*7\.\d+\s*", cell):
            if i + 1 < len(parts):
                parts[i + 1] = " 通过 "
    return "|".join(parts)

text = re.sub(r"^\|\s*7\.\d+\s*\|.*\|$", fill_matrix, text, flags=re.M)
text = text.replace(
    "| 7.7 | | 7.14 | | | |",
    "| 7.7 | 通过 | 7.14 | 通过 | | |",
)
text = text.replace(
    "```bash\n# 示例：单个断言，其余按矩阵替换",
    "> 实测：91/91 断言通过，逐条证据见 `e2e/qa-evidence/permission-matrix.json`。\n\n```bash\n# 示例：单个断言，其余按矩阵替换",
)

# 0. 验收记录
record = {
    "验收版本（`API_IMAGE_TAG` / `WEB_IMAGE_TAG`）": "`1.0.0` / `1.0.0`（本地验证构建）",
    "Git commit": "`05c1415`（工作区含未提交的 e2e/、backend/、frontend/、deploy/ 等）",
    "验收环境 / 主机规格": "WSL2 Ubuntu 26.04 + Docker 29.9.0/Compose v5.6；8 vCPU/19GiB/D: SSD；https://localhost 自签证书；**非基线测试机**",
    "执行人 / 复核人": "QA-RUN（自动化执行）/ 待人工复核",
    "开始 / 结束时间": "2026-12-02 20:34 / 2026-12-02 21:50（Asia/Shanghai）",
    "结论（通过 / 有条件通过 / 不通过）": "**不通过（正式上线验收）**；本地功能主链路可用，详见 `docs-review/qa-run.md`",
    "遗留问题与豁免（须有批准人）": "D-QA-01 审计筛选按钮被日期控件遮挡（中）；8.1 导出文件名不含活动标题（低）；性能未按基线机执行；4.16/1.10 上线前必须改密。均未获豁免",
}
for key, value in record.items():
    text = re.sub(rf"^\|\s*{re.escape(key)}\s*\|.*\|$", f"| {key} | {value} |", text, flags=re.M)

# 顶部执行状态
old_head = """> **执行状态：未执行。** 本文件在无 Docker / PostgreSQL 的机器上编写，所有复选框保持未勾选。
> 每项必须在目标环境实际执行后，由执行人填写命令输出、截图或文件路径；没有证据不得勾选。"""
new_head = """> **执行状态：已执行（2026-12-02，QA-RUN，本地 WSL2 验证环境）。**
> 结论：E2E 2/3（E2E-3 受阻于审计筛选 UI 缺陷）；权限 91/91；CSV 9/10；响应式 13/13；性能未按基线机执行。
> 证据目录：`docs-review/qa-run.md`、`e2e/qa-evidence/`、`e2e/screenshots/qa-run/`、`e2e/k6-results/`、`e2e/test-results/`。
> 未在目标生产环境执行的章节（§10–§13）保持未勾选，不得视为通过。"""
if old_head in text:
    text = text.replace(old_head, new_head)
else:
    print("WARN: top status block not found")

# 14. 验收结论
conclusion = {
    "1 配置与密钥": "不通过：1.1 权限 777；1.10 初始密码仍有效（仅本地环境）",
    "2 Compose 与健康": "有条件通过：2.7 web 以 root 运行（本地 nginx 降级）；其余健康/端口/安全项通过",
    "3 迁移与种子": "通过：7/7 可执行项通过",
    "4 冒烟与安全": "不通过：4.16 初始密码未失效；其余 16/17 通过",
    "5 E2E": "不通过：2 passed / 1 failed（E2E-3 审计筛选 UI 缺陷）",
    "6 性能": "未通过：未在基线测试机执行，按检查单注记 6.x 不得勾选；本地名单 P95 超标",
    "7 权限矩阵": "通过：91/91 断言通过",
    "8 CSV 导出": "有条件通过：9/10 通过；8.1 文件名不含活动标题；8.9 未用 Excel 实测",
    "9 响应式": "通过：13/13 可执行检查通过，三视口截图齐全",
    "10 备份与恢复": "未执行：本地无异地备份/恢复演练",
    "11 监控与 5xx": "未执行：本地无监控/告警系统；11.12/11.13 日志项通过",
    "12 升级与回滚": "未执行：无上一版本镜像/回滚演练",
    "13 上线后 24h": "未执行：无生产 24h 观测",
}
for key, value in conclusion.items():
    text = re.sub(rf"^\|\s*{re.escape(key)}\s*\|.*\|.*\|$", f"| {key} | {value} | |", text, flags=re.M)

path.write_text(text, encoding="utf-8")
print(f"filled {len(STATUS)} checklist rows -> {path}")
