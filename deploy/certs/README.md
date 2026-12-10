# TLS 证书目录

仓库中的 `deploy/certs/` 只保存本说明，**不要把真实证书或私钥提交到 git**。生产证书放在宿主机：

```text
${DATA_ROOT}/certs/
├─ fullchain.pem   # 服务器证书 + 中间证书，644
└─ privkey.pem     # 私钥，600
```

`docker-compose.yml` 将该目录只读挂载到容器 `/etc/nginx/certs/`。Nginx 使用固定文件名：

- `/etc/nginx/certs/fullchain.pem`
- `/etc/nginx/certs/privkey.pem`

## 权限

`web` 以 `nginxinc/nginx-unprivileged` 的 UID/GID `101:101` 运行。证书文件的属主必须是
`101:101`，且 `DATA_ROOT` 到 `certs/` 的各级父目录都要允许 UID 101 遍历（例如 `DATA_ROOT`
为 `755` 或至少 `o+x`，`certs/` 为 `750`）：

```sh
sudo chown -R 101:101 "${DATA_ROOT}/certs"
sudo chmod 750 "${DATA_ROOT}/certs"
sudo chmod 644 "${DATA_ROOT}/certs/fullchain.pem"
sudo chmod 600 "${DATA_ROOT}/certs/privkey.pem"
```

不要用 `chmod 644 privkey.pem` 或全局可读目录绕开权限问题。

## 替换与续期

1. 原子替换证书和私钥（先写临时文件，再 `mv` 覆盖）。
2. 校验文件权限仍为上面的值。
3. 平滑重载：`docker compose exec web nginx -s reload`。
4. 立即检查 `curl -kI https://127.0.0.1/healthz` 和证书到期时间。

证书距到期小于 30 天必须触发告警；签发方式由组织证书流程决定，本仓库不自动申请证书。
