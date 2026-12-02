# qBittorrent Web API

WebUI API 的路径前缀为 `/api/v2`。本文覆盖脚本用到的端点、字段含义与易错点。

内容对应 Web API 2.11（qBittorrent 5.x），并标注 4.x 差异。实际版本用 `webapi-version` 查询；与官方 Wiki 冲突时以 Wiki 和源码为准：

- 5.x：<https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-(qBittorrent-5.0)>
- 4.1 及更早：<https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-(qBittorrent-4.1)>
- 源码：<https://github.com/qbittorrent/qBittorrent/tree/master/src/webui/api>

## 认证

- `POST /auth/login`：表单 `username`、`password`。成功返回 `Ok.` 并设置 `SID` cookie，失败返回 `Fails.`。
- 后续请求带 `Cookie: SID=<值>` 与 `Referer: <WebUI 地址>`。
- WebUI 开启「对本地网段跳过认证」时，没有 cookie 也能访问；此时登录接口可能仍返回 403。
- 只有 cookie，没有 API key 或 token。会话失效后重新登录。
- `POST /auth/logout` 注销，脚本未封装。

## 端点与参数

### GET /torrents/info

查询参数：`filter`、`category`、`tag`、`sort`、`reverse`、`limit`、`offset`、`hashes`（`|` 分隔）。

`filter` 取值：`all`、`downloading`、`seeding`、`completed`、`paused`/`stopped`、`active`、`inactive`、`resumed`/`running`、`stalled`、`stalled_uploading`、`stalled_downloading`、`errored`。Web API 2.11+ 使用 `stopped`/`running`，更早版本使用 `paused`/`resumed`。

返回对象数组，常用字段：

| 字段 | 含义 |
|---|---|
| `hash` | 种子哈希，多数操作的入参 |
| `name` | 名称 |
| `state` | 状态字符串，见下 |
| `progress` | 0–1 |
| `size` / `completed` / `amount_left` | 字节 |
| `dlspeed` / `upspeed` | 字节/秒 |
| `eta` | 预计剩余秒数，`8640000` 表示未知 |
| `ratio` | 分享率 |
| `category` / `tags` | 分类，标签为逗号分隔字符串 |
| `save_path` | 实际保存路径 |
| `auto_tmm` | 是否由自动种子管理决定保存路径 |

状态值：`error`、`missingFiles`、`uploading`、`pausedUP`/`stoppedUP`、`queuedUP`、`stalledUP`、`checkingUP`、`forcedUP`、`allocating`、`downloading`、`metaDL`、`pausedDL`/`stoppedDL`、`queuedDL`、`stalledDL`、`checkingDL`、`forcedDL`、`checkingResumeData`、`moving`、`unknown`。`pausedUP`/`pausedDL` 是 4.x 名称，5.0+ 改为 `stoppedUP`/`stoppedDL`。

`stalledUP` 表示已完成做种但没有上传流量，`stalledDL` 表示未完成且无下载进度。前者不是故障。

### GET /torrents/properties?hash=

单种子详情：`save_path`、`piece_size`、`pieces_num`、`seeds`、`peers`、`dl_limit`、`up_limit`、`time_elapsed`、`seeding_time`、`completion_date` 等。`auto_tmm` 只在 `/torrents/info` 返回，本端点没有。

### GET /torrents/files?hash=

文件数组，字段 `name`、`size`、`progress`、`priority`（`0` 跳过、`1` 普通、`6` 最高）、`piece_range`、`availability`。

### GET /torrents/trackers?hash=

字段 `url`、`status`（`0` 禁用、`1` 未联系、`2` 工作中、`3` 更新中、`4` 不工作）、`num_peers`、`num_seeds`、`msg`。

### POST /torrents/add

表单字段：

| 字段 | 说明 |
|---|---|
| `urls` | 磁力或 HTTP 链接，多行分隔 |
| `torrents` | multipart 文件 |
| `savepath` | 保存路径；`autoTMM=true` 时被忽略 |
| `category` | 分类名，不存在时不生效 |
| `tags` | 逗号分隔 |
| `paused` / `stopped` | `true`/`false`；4.x 用 `paused`，5.0+ 用 `stopped` |
| `skip_checking` | 跳过校验 |
| `root_folder` | 是否建顶层目录 |
| `autoTMM` | 自动种子管理 |

成功返回 `Ok.`，失败返回 `Fails.`，两种情况 HTTP 都是 200。`Fails.` 表示链接无效、表单损坏、保存目录不可写或分类不存在。

磁力链接里的 `&tr=` 只有在表单编码正确时才保留。把整条磁力塞进未编码的 `-d "urls=..."` 字符串，服务端会把 `&` 当成字段分隔符，`urls` 只剩第一个 `&` 之前的部分。脚本用 multipart `-F` 提交，不受影响。

### POST /torrents/pause、/resume（4.x）；/stop、/start（5.0+）

表单 `hashes`，`|` 分隔。Web API 2.11+ 只提供 `/stop`、`/start`，更早版本使用 `/pause`、`/resume`。

### POST /torrents/delete

表单 `hashes`、`deleteFiles`。`deleteFiles=true` 删除已下载文件，不可恢复。

### POST /torrents/recheck、/reannounce

表单 `hashes`。

### POST /torrents/setCategory

表单 `hashes`、`category`。分类不存在时返回 409。

### POST /torrents/addTags、/removeTags

表单 `hashes`、`tags`（逗号分隔）。

### GET /torrents/categories

对象，键为分类名，值为 `{"name":"...","savePath":"..."}`。

### GET /torrents/tags

字符串数组。

### GET /transfer/info

字段 `dl_info_speed`、`up_info_speed`、`dl_info_data`、`up_info_data`、`connection_status`（`connected`/`firewalled`/`disconnected`）。

### GET /transfer/downloadLimit、/uploadLimit

纯文本整数，字节/秒，`0` 表示不限。

### POST /transfer/setDownloadLimit、/setUploadLimit

表单 `limit`，整数字节/秒。

### POST /transfer/toggleSpeedLimitsMode

切换备用限速，无参数。

### GET /app/version、/app/preferences

版本为纯文本；`preferences` 为对象，含 `save_path`、`temp_path`、`max_connec`、`alt_dl_limit` 等。`POST /app/setPreferences` 用表单字段 `json=<JSON>` 修改设置。

## 脚本未封装的端点

| 端点 | 用途 |
|---|---|
| `GET /log/main?last_known_id=-1` | 主日志 |
| `GET /log/peers?last_known_id=-1` | 节点日志 |
| `GET /rss/items`、`POST /rss/addFeed`、`POST /rss/removeItem` | RSS 订阅 |
| `GET /rss/rules`、`POST /rss/setRule` | RSS 自动下载规则 |
| `POST /torrents/createCategory` | 新建分类，字段 `category`、`savePath` |
| `POST /torrents/editCategory` | 修改分类路径 |
| `POST /torrents/removeCategories` | 删除分类，字段 `categories`（换行分隔） |
| `POST /torrents/setLocation` | 迁移保存位置 |
| `POST /torrents/setAutoManagement` | 开关自动种子管理 |
| `GET /torrents/pieceStates`、`/pieceHashes` | 分片状态与哈希 |
| `POST /torrents/topPriors` | 置顶队列 |

## 版本差异

- 4.2+ 支持标签。
- 4.3+ 完善 RSS 与分类管理。
- 5.0+（Web API 2.11）把 `pause`/`resume` 改名为 `stop`/`start`，`filter=paused`、添加参数 `paused` 改为 `stopped`。
- 字段随版本增删，缺失字段按不存在处理。
