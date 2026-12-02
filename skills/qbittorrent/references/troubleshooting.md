# 排障

以下命令都通过 `scripts/qbit-api.sh` 执行，环境变量按 `SKILL.md` 配置。

## 认证

### 退出码 1，`HTTP 403`

WebUI 拒绝匿名访问。设置 `QBITTORRENT_USERNAME` 与 `QBITTORRENT_PASSWORD`，并确认 WebUI 选项 → 连接 → 认证里已启用认证。

若开着「对本地网段跳过认证」，确认发起请求的源 IP 在跳过列表内。容器部署时源 IP 可能是网桥地址，不是宿主机的局域网地址。

### 退出码 1，`登录失败`

凭据错误，或该 IP 被 WebUI 的封禁规则拦截。用 `GET /log/main` 查服务端记录。

### 会话很快失效

`SID` 与 IP、User-Agent 绑定。把 `QBIT_COOKIE` 指向固定路径可跨次复用；切换出口 IP 后重新登录。

## 连接

### 退出码 1，`请求失败`

脚本连不上 WebUI。确认地址、端口可从当前主机访问，WebUI 监听地址不是仅回环地址。

HTTPS 自签证书会让 curl 校验失败。用 `https://` 时必须让系统信任该证书；脚本不跳过证书校验。

## 种子

### `add` 返回 `Fails.`

链接无效、`.torrent` 损坏、保存目录不可写、分类不存在。先用 `add-file` 排除磁力问题，再查服务端日志。

### 添加成功但文件在别处

`auto_tmm=true` 时保存路径由分类决定，`savepath` 被忽略。需要固定路径时先关闭自动种子管理，再设置 `savepath`。

### 一整排 `stalledUP`

已完成做种但没有上传流量，常见原因是队列上限或无人下载，不是故障。`stalledDL` 才表示未完成且没有下载进度。

### 删除后空间没释放

`delete` 默认保留文件，加 `--files` 才删除已下载内容。

### 限速不生效

备用限速开启时会覆盖全局限速，用 `speedlimit` 与 `toggle-alt-speed` 核对。单种子限速优先于全局设置。

## 版本

### `HTTP 404`

端点不存在于当前版本。用 `version` 查应用版本，`webapi-version` 查 API 版本，再到对应版本的官方 Wiki 核对。

### 返回字段缺失

API 跨版本有增删，按字段不存在处理，不要假定一定存在。

## 服务端日志

首选 `GET /log/main?last_known_id=-1`。容器部署看容器日志；日志文件位置由 qBittorrent 的配置目录决定，不要假定固定路径。
