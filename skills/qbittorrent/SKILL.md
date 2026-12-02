---
name: qbittorrent
description: 通过 qBittorrent WebUI API 查询与管理种子（列表、详情、添加、暂停、恢复、删除、限速、分类、标签）。在用户要求查看下载状态、增删种子或调整限速时使用。
---

# qBittorrent

调用 `scripts/qbit-api.sh` 访问 qBittorrent WebUI API。脚本带登录、会话缓存与错误映射，不要自己拼 curl。依赖 `curl`。

## 配置

连接与凭据只从环境变量读取，脚本不接受同名命令行参数：

| 变量 | 必填 | 说明 |
|---|---|---|
| `QBITTORRENT_URL` | 是 | WebUI 地址，如 `http://<host>:<port>` |
| `QBITTORRENT_USERNAME` | 否 | 登录用户名，与 `QBITTORRENT_PASSWORD` 成对设置 |
| `QBITTORRENT_PASSWORD` | 否 | 登录密码 |
| `QBIT_COOKIE` | 否 | SID 缓存文件路径；省略则每次运行重新探测，不落盘 |

未提供账密时，脚本先匿名请求 `/api/v2/app/version`：源 IP 在 WebUI 白名单内则直接可用；返回 403 才登录。登录被拒且无账密时以退出码 1 结束，不会反复重试。

## 调用

```bash
export QBITTORRENT_URL=<URL>
export QBITTORRENT_USERNAME=<USER>    # 白名单免认证时省略
export QBITTORRENT_PASSWORD=<PASS>
export QBIT_COOKIE=<FILE>             # 如 ${XDG_STATE_HOME:-$HOME/.local/state}/qbittorrent/sid

scripts/qbit-api.sh list --filter downloading
```

`QBIT_COOKIE` 的上级目录需已存在，脚本不创建目录。

## 命令

| 命令 | 说明 |
|---|---|
| `list [--filter F] [--category C] [--tag T] [--sort S] [--limit N] [--offset N]` | 种子列表，JSON 数组 |
| `info <hash>` / `files <hash>` / `trackers <hash>` | 属性、文件、tracker |
| `add <magnet\|url> [--category C] [--tags T] [--paused]` | 添加种子 |
| `add-file <path> [--category C] [--tags T] [--paused]` | 从 `.torrent` 添加 |
| `pause \| resume \| recheck \| reannounce <hash\|all>` | 批量操作传 `all` |
| `delete <hash> [--files]` | `--files` 同时删已下载文件；不接受 `all` |
| `set-category <hash> <category>` | 改分类 |
| `add-tags \| remove-tags <hash> <tags>` | 标签用逗号分隔 |
| `categories` / `tags` / `transfer` / `version` / `webapi-version` / `preferences` | 查询 |
| `speedlimit` | 输出 `{"download":N,"upload":N}`，单位字节/秒 |
| `set-speedlimit [--down N] [--up N]` | `N` 可带 `K`/`M`/`G` 后缀 |
| `toggle-alt-speed` | 切换备用限速 |

`--filter` 取值：`all`、`downloading`、`seeding`、`completed`、`paused`/`stopped`、`active`、`inactive`、`stalled`、`stalled_uploading`、`stalled_downloading`、`errored`。`paused` 与 `stopped` 等价，脚本按 Web API 版本转换。

## 输出与退出码

- 查询命令把 API 返回原样写到 stdout：JSON 对象/数组，`version` 为纯文本，`speedlimit` 为脚本生成的 JSON。
- 写操作成功时无输出，以退出码表示结果。
- 进度与告警写 stderr。
- `0` 成功；`1` 网络错误、HTTP 非 2xx、服务端返回 `Fails.`；`2` 参数或环境变量错误。

## 失败处理

| 现象 | 处理 |
|---|---|
| 退出码 2，`缺少环境变量 QBITTORRENT_URL` | 导出该变量后重试 |
| 退出码 1，`HTTP 403` | 设置账密；确认源 IP 在 WebUI 白名单内 |
| 退出码 1，`登录失败` | 核对账密，检查 WebUI 是否封禁该 IP |
| 退出码 1，`服务端拒绝添加` | 链接或 `.torrent` 无效、保存目录不可写、分类不存在；用 `add-file` 排除磁力问题 |
| 退出码 1，`请求失败` | WebUI 不可达；核对地址、端口与 TLS 证书 |

按症状排查见 `references/troubleshooting.md`；端点、参数与字段含义见 `references/api.md`。脚本未覆盖的端点（日志、RSS、创建分类、修改设置）在 `api.md` 列出，需要时按其中的表单字段直连。

## 文档来源

- 官方 WebUI API（5.x）：<https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-(qBittorrent-5.0)>
- 官方 WebUI API（4.1 及更早）：<https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-(qBittorrent-4.1)>
- 端点定义的源码：<https://github.com/qbittorrent/qBittorrent/tree/master/src/webui/api>

遇到 404、参数被拒或字段含义不一致时，先用 `webapi-version` 确认实际 API 版本，再到对应版本的 Wiki 核对字段名；以官方 Wiki 与源码为准，不要按本文档猜。

## 注意事项

- `list` 全量输出可能很大，先用 `--filter`/`--category`/`--limit` 收窄，再解析 JSON。
- `add` 成功与失败都可能返回 HTTP 200，区别在 body 是 `Ok.` 还是 `Fails.`；脚本把 `Fails.` 映射为退出码 1。
- 添加成功后回查 `list --limit` 结果里的 `save_path` 与 `auto_tmm`（`info` 不返回 `auto_tmm`）：`auto_tmm=true` 时保存路径由分类决定，显式 `savepath` 会被忽略。
- `delete --files` 不可恢复，执行前必须向用户确认。
- `stalledUP` 表示已完成做种但没有上传流量，不是故障；`stalledDL` 才表示未完成且无下载进度。
- 单种子限速优先于 `set-speedlimit`；备用限速开启时全局限速被覆盖，用 `speedlimit` 与 `toggle-alt-speed` 核对。
- `pause`/`resume` 在 Web API 2.11+ 走 `/stop`/`/start`，更早版本走 `/pause`/`/resume`；脚本按 `webapiVersion` 自动选择。
