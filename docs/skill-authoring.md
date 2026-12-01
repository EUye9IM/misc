# Skill 开发规范

适用于 `skills/` 下的所有 skill。一个 skill 是 `skills/<name>/` 目录，入口 `SKILL.md`。

```
skills/
└── jm-lookup/
    ├── SKILL.md          # 入口：何时用、跑哪个脚本、参数含义
    ├── scripts/          # 可执行逻辑
    └── references/       # 长说明、接口细节、判断依据
```

## 1. 能写成脚本的必须是脚本

判定：`SKILL.md` 里出现下列任一情形，就要把这段逻辑放进 `scripts/` 下的程序。

- 命令序列超过一条，或需要按上一步输出决定下一步
- 需要解析响应（JSON/HTML/XML）、遍历分页、去重、排序、拼接
- 需要重试、超时、并发、限速
- 需要读写文件、维护状态、计算校验值
- 同一段命令在同一文件里出现两次以上

`SKILL.md` 只保留这些内容：

- 触发条件（什么时候该用）
- 调用哪个脚本、必填与可选参数
- 输出的结构与字段含义
- 失败时的处理（退出码、常见错误对应动作）

允许写在 `SKILL.md` 里的命令，限于单条只读诊断命令，例如 `docker compose ps`、`curl -sI https://example.com`、`python3 scripts/x.py --help`。

脚本约定：

- 语言按依赖可用性选 Python 3 或 bash，需要第三方库时在 `SKILL.md` 写明依赖名
- 退出码：`0` 成功，`1` 运行失败，`2` 参数错误
- `--help` 输出全部参数、必填项与环境变量，且不发起网络请求
- 输出结构化结果（JSON 或逐行记录）写到 stdout，进度与警告写到 stderr
- 脚本路径相对 skill 目录解析，不使用调用方的当前目录

## 2. 环境差异通过参数传入

skill 内容对所有部署一致。凡是随环境变化的量，都由调用方传入；与环境无关的量写在代码里做默认值。

必须参数化的量：

| 类别 | 例子 |
|---|---|
| 主机与端口 | 服务地址、端口、容器名、数据库 DSN |
| 代理 | 代理地址与协议、是否绕过代理 |
| 凭据 | API key、cookie、登录态文件路径 |
| 路径 | 工作目录、状态文件、缓存目录、输出目录 |
| 行为开关 | 超时、并发数、重试次数、语言、是否 dry-run（带默认值的开关量可省略） |

传入方式二选一：

- 命令行长参数：`--proxy`、`--timeout`、`--state-dir`、`--db-url`
- 环境变量：适用于调用方本来就会导出的量，例如家目录、`HTTP_PROXY`/`HTTPS_PROXY`、运行时目录、凭据

同一个量只读一种来源：要么只看命令行参数，要么只看环境变量。不写「参数缺失就读环境变量，再缺失就用常量」这类链式回退。

默认值按量区分：

- 与环境无关的量（超时、并发数、重试次数、输出目录相对路径）直接写在代码里，有默认值就可以省略不传
- 环境相关的量（主机、端口、代理、凭据、状态目录）不写默认值，必须由调用方给出，缺失时打印缺失项名并退出 `2`
- 可省略的开关量省略即关闭（`--dry-run`）
- 每个参数都在 `--help` 说明，用环境变量的在 `--help` 里写出变量名

不允许出现在 `SKILL.md` 与 `scripts/` 中的宿主特征：

- 绝对路径：`/opt/...`、`/home/<user>/...`、`/mnt/...`
- 家目录与运行时目录引用：`~/.<tool>/...`、`$<TOOL>_HOME/...`
- 固定内网地址：`192.168.*`、`10.*`、`172.16.*`–`172.31.*`、写死的 `127.0.0.1:<port>`
- 具体代理地址、容器名、用户名、主机名

公开的第三方服务地址（`https://api.github.com`、`https://www.pixiv.net`）属于接口定义，照常写在脚本里。

### 本地文件的存放位置

需要落盘的文件按用途选目录，不往 `/tmp` 放需要跨次运行保留的东西：

| 用途 | 位置 | 典型内容 |
|---|---|---|
| 缓存 | `$XDG_CACHE_HOME/<skill>`（默认 `~/.cache/<skill>`） | 索引、下载结果、可重新获取的数据 |
| 状态 | `$XDG_STATE_HOME/<skill>`（默认 `~/.local/state/<skill>`） | 已读标记、分页游标、运行计数、上次成功时间 |
| 单次临时 | `/tmp` 或 `tempfile` | 只在下一次运行前就失效的中间文件 |

`SKILL.md` 的调用示例里直接写 `${XDG_CACHE_HOME:-$HOME/.cache}/<skill>` 这类带环境变量回退的形式；脚本只接收 `--cache-dir`/`--state-dir` 参数，自己不拼路径、不读 `$HOME`。

## 3. 不含敏感信息

`skills/` 提交到 git，任何文件都按公开内容对待。

不允许出现：token、API key、cookie、session id、密码、私钥、webhook 完整 URL、邮箱、手机号、真实姓名、内网地址、代理凭据（含「用户名:密码@host」形式的地址）。

允许出现的形式：

- 占位符：`<TENOR_API_KEY>`、`YOUR_PROXY_URL`、`PHPSESSID=…`
- 变量名与读取方式：`os.environ.get("PIXIV_COOKIE")`、`--cookie-file`
- 公开的 endpoint、公开文档链接

需要在 `SKILL.md` 说明凭据从哪来时，写「从环境变量 `X` 读取，或 `--cookie-file` 指定」，不写具体值。

## 4. 提交前检查

```bash
# 敏感信息与宿主特征
grep -rniE '(api[_-]?key|token|cookie|password|passwd|secret|bearer)[[:space:]]*[:=][[:space:]]*["'"'"'][^"'"'"']+|192\.168\.|10\.[0-9]{1,3}\.|172\.(1[6-9]|2[0-9]|3[01])\.|/opt/|/home/|/mnt/|~/\.' skills/
# 语法
find skills -name '*.py' -exec python3 -m py_compile {} +
# 帮助可读、可离线执行
python3 skills/<name>/scripts/<script>.py --help
```

两条 grep 无输出、`py_compile` 通过、`--help` 正常打印参数与用到的环境变量，才算通过。

## 5. frontmatter

只写 Agent Skills 规范定义的字段，实际用到的是两个：

```yaml
---
name: jm-lookup
description: 用 JM/禁漫编号查作品元数据（标题/作者/标签/页数）。在用户给出编号并要求查作品信息时使用。
---
```

- `name`：小写字母、数字、连字符，与目录名一致
- `description`：一句功能 + 一句触发条件，不超过 1024 字符
- 不写 `author`、`metadata`、`prerequisites`、`platforms`、`version` 等非标准字段

## 6. references/

放长内容：接口字段表、判断依据、易错点、站点差异。`SKILL.md` 用相对路径引用（`references/mirror-and-app-api.md`），并在正文说明什么情况下读它。`references/` 里的内容同样遵守第 2、3 节。
