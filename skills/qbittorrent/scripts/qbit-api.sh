#!/usr/bin/env bash
# qBittorrent WebUI API CLI.
# 连接与凭据只从环境变量读取，行为参数走命令行。

set -uo pipefail

usage() {
    cat <<'EOF'
qBittorrent WebUI API CLI

用法: qbit-api.sh <命令> [参数...]

环境变量（只从环境读取，不接受同名命令行参数）:
  QBITTORRENT_URL        必填，WebUI 地址，如 http://<host>:<port>
  QBITTORRENT_USERNAME   可选，登录用户名；与 PASSWORD 同时设置
  QBITTORRENT_PASSWORD   可选，登录密码；与 USERNAME 同时设置
  QBIT_COOKIE            可选，SID 缓存文件路径；省略则每次运行重新探测

命令:
  list [--filter F] [--category C] [--tag T] [--sort S] [--limit N] [--offset N]
                                 种子列表，输出 JSON 数组
  info <hash>                    种子属性
  files <hash>                   种子文件列表
  trackers <hash>                tracker 列表

  add <magnet|url> [--category C] [--tags T] [--paused]
                                 添加种子；磁力按 multipart 提交，&tr= 不被截断
  add-file <path> [--category C] [--tags T] [--paused]
                                 从 .torrent 文件添加

  pause <hash|all>               暂停
  resume <hash|all>              恢复
  delete <hash> [--files]        删除；--files 同时删除已下载文件，不可恢复
  recheck <hash|all>             重新校验
  reannounce <hash|all>          向 tracker 重新通告

  set-category <hash> <category>
  add-tags <hash> <tags>         多个标签用逗号分隔
  remove-tags <hash> <tags>

  categories                     分类列表
  tags                           标签列表
  transfer                       全局传输信息
  speedlimit                     当前限速，输出 {"download":N,"upload":N}
  set-speedlimit [--down N] [--up N]
                                 设置限速；N 默认字节/秒，可带 K/M/G 后缀
  toggle-alt-speed               切换备用限速
  version                        应用版本
  webapi-version                 Web API 版本（判断端点与字段差异）
  preferences                    应用设置

--filter 取值: all downloading seeding completed paused stopped active inactive
               stalled stalled_uploading stalled_downloading errored
               paused 与 stopped 等价，按 Web API 版本自动转换

pause/resume 在 Web API 2.11+ 走 stop/start，更早走 pause/resume，脚本自动选择。

退出码:
  0  成功
  1  运行失败（网络错误、HTTP 非 2xx、服务端返回 Fails.）
  2  参数或环境变量错误

写操作（add/add-file/pause/resume/delete/recheck/reannounce/set-category/
add-tags/remove-tags/set-speedlimit/toggle-alt-speed）成功时不输出内容。
EOF
}

die() {
    printf 'ERROR: %s\n' "$2" >&2
    exit "$1"
}

need_value() {
    [[ $# -ge 2 && -n "$2" ]] || die 2 "参数 $1 需要一个取值"
}

QBIT_URL="${QBITTORRENT_URL:-}"
QBIT_USER="${QBITTORRENT_USERNAME:-}"
QBIT_PASS="${QBITTORRENT_PASSWORD:-}"
COOKIE_FILE="${QBIT_COOKIE:-}"
SID=""
WEBAPI_VERSION=""

validate_env() {
    [[ -n "$QBIT_URL" ]] || die 2 "缺少环境变量 QBITTORRENT_URL"
    case "$QBIT_URL" in
        http://?*|https://?*) ;;
        *) die 2 "QBITTORRENT_URL 必须以 http:// 或 https:// 开头并带主机名" ;;
    esac
    QBIT_URL="${QBIT_URL%/}"

    if [[ -n "$QBIT_USER" && -z "$QBIT_PASS" ]]; then
        die 2 "设置了 QBITTORRENT_USERNAME 但缺少 QBITTORRENT_PASSWORD"
    fi
    if [[ -z "$QBIT_USER" && -n "$QBIT_PASS" ]]; then
        die 2 "设置了 QBITTORRENT_PASSWORD 但缺少 QBITTORRENT_USERNAME"
    fi

    if [[ -n "$COOKIE_FILE" ]]; then
        local dir
        dir=$(dirname "$COOKIE_FILE")
        [[ -d "$dir" ]] || die 2 "QBIT_COOKIE 所在目录不存在: $dir"
    fi
}

probe_anonymous() {
    local code
    code=$(curl -sS -o /dev/null -w '%{http_code}' \
        "$QBIT_URL/api/v2/app/version" 2>/dev/null)
    printf '%s' "${code:-000}"
}

probe_with_sid() {
    local code
    code=$(curl -sS -o /dev/null -w '%{http_code}' \
        -H "Cookie: SID=$1" \
        "$QBIT_URL/api/v2/app/version" 2>/dev/null)
    printf '%s' "${code:-000}"
}

login() {
    [[ -n "$QBIT_USER" && -n "$QBIT_PASS" ]] \
        || die 1 "WebUI 拒绝匿名访问，需要设置 QBITTORRENT_USERNAME 与 QBITTORRENT_PASSWORD"

    local headers body code sid
    headers=$(mktemp "${TMPDIR:-/tmp}/qbit-api.XXXXXX") || die 1 "无法创建临时文件"
    body=$(mktemp "${TMPDIR:-/tmp}/qbit-api.XXXXXX") || {
        rm -f "$headers"
        die 1 "无法创建临时文件"
    }

    if ! code=$(curl -sS -D "$headers" -o "$body" -w '%{http_code}' -X POST \
            -H "Referer: $QBIT_URL" \
            --data-urlencode "username=$QBIT_USER" \
            --data-urlencode "password=$QBIT_PASS" \
            "$QBIT_URL/api/v2/auth/login"); then
        rm -f "$headers" "$body"
        die 1 "登录请求失败: $QBIT_URL/api/v2/auth/login"
    fi

    sid=$(sed -n 's/.*[Ss]et-[Cc]ookie:[[:space:]]*SID=\([^;]*\).*/\1/p' "$headers" | head -n 1)
    rm -f "$headers"

    if [[ -z "$sid" ]]; then
        local msg
        msg=$(cat "$body")
        rm -f "$body"
        die 1 "登录失败（HTTP $code）${msg:+ — $msg}"
    fi
    rm -f "$body"

    SID="$sid"

    if [[ -n "$COOKIE_FILE" ]]; then
        if ! ( umask 077; printf '%s\n' "$SID" > "$COOKIE_FILE" ) 2>/dev/null; then
            printf '警告: 无法写入 QBIT_COOKIE: %s\n' "$COOKIE_FILE" >&2
        fi
    fi
}

ensure_session() {
    [[ -n "$SID" ]] && return 0

    if [[ -n "$COOKIE_FILE" && -r "$COOKIE_FILE" ]]; then
        local cached
        cached=$(head -n 1 "$COOKIE_FILE" | sed 's/^SID=//')
        if [[ -n "$cached" && "$(probe_with_sid "$cached")" == "200" ]]; then
            SID="$cached"
            return 0
        fi
    fi

    local code
    code=$(probe_anonymous)
    [[ "$code" == "200" ]] && return 0
    [[ "$code" == "403" ]] \
        || die 1 "无法访问 $QBIT_URL/api/v2/app/version（HTTP ${code:-000}）"

    login
}

api_call() {
    local method="$1" endpoint="$2"
    shift 2

    ensure_session

    local body code cookie_args
    body=$(mktemp "${TMPDIR:-/tmp}/qbit-api.XXXXXX") || die 1 "无法创建临时文件"
    cookie_args=()
    [[ -n "$SID" ]] && cookie_args=(-H "Cookie: SID=$SID")

    if ! code=$(curl -sS -X "$method" \
            ${cookie_args[@]+"${cookie_args[@]}"} \
            -H "Referer: $QBIT_URL" \
            "$@" \
            -o "$body" -w '%{http_code}' \
            "$QBIT_URL$endpoint"); then
        rm -f "$body"
        die 1 "请求失败: $method $endpoint"
    fi

    if [[ "$code" != 2* ]]; then
        local msg
        msg=$(cat "$body")
        rm -f "$body"
        die 1 "HTTP $code: $method $endpoint${msg:+ — $msg}"
    fi

    cat "$body"
    if [[ -s "$body" ]] && [[ -n "$(tail -c 1 "$body")" ]]; then
        printf '\n'
    fi
    rm -f "$body"
    return 0
}

# 5.0 起 Web API 2.11 把 pause/resume 改名为 stop/start，
# 同时 filter=paused 与添加参数 paused 改为 stopped。
webapi_at_least_2_11() {
    local v major minor
    if [[ -z "$WEBAPI_VERSION" ]]; then
        WEBAPI_VERSION=$(api_call GET /api/v2/app/webapiVersion) || return 1
    fi

    v="$WEBAPI_VERSION"
    major="${v%%.*}"
    minor="${v#*.}"
    minor="${minor%%.*}"
    case "${major}${minor}" in
        ''|*[!0-9]*) return 1 ;;
    esac

    [[ "$major" -gt 2 ]] && return 0
    [[ "$major" -eq 2 && "$minor" -ge 11 ]] && return 0
    return 1
}

all_hashes() {
    local json hashes
    json=$(api_call GET /api/v2/torrents/info -G --data-urlencode "hashes=all") || exit 1
    hashes=$(printf '%s' "$json" \
        | grep -o '"hash":"[^"]*"' \
        | sed 's/.*"hash":"//; s/"$//' \
        | paste -sd '|' -)
    [[ -n "$hashes" ]] || die 1 "没有可操作的种子"
    printf '%s' "$hashes"
}

resolve_hashes() {
    if [[ "$1" == "all" ]]; then
        all_hashes
    else
        printf '%s' "$1"
    fi
}

cmd_list() {
    local filter="" category="" tag="" sort="" limit="" offset=""
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --filter)   need_value "$@"; filter="$2"; shift 2 ;;
            --category) need_value "$@"; category="$2"; shift 2 ;;
            --tag)      need_value "$@"; tag="$2"; shift 2 ;;
            --sort)     need_value "$@"; sort="$2"; shift 2 ;;
            --limit)    need_value "$@"; limit="$2"; shift 2 ;;
            --offset)   need_value "$@"; offset="$2"; shift 2 ;;
            *) die 2 "list 不认识的参数: $1" ;;
        esac
    done

    case "$filter" in
        ""|all|downloading|seeding|completed|paused|stopped|active|inactive|\
        stalled|stalled_uploading|stalled_downloading|errored) ;;
        *) die 2 "无效的 --filter: $filter" ;;
    esac
    case "$filter" in
        paused|stopped)
            if webapi_at_least_2_11; then
                filter="stopped"
            else
                filter="paused"
            fi
            ;;
    esac
    case "$limit" in ""|*[!0-9]*) [[ -z "$limit" ]] || die 2 "无效的 --limit: $limit" ;; esac
    case "$offset" in ""|*[!0-9]*) [[ -z "$offset" ]] || die 2 "无效的 --offset: $offset" ;; esac

    local args
    args=()
    [[ -n "$filter" ]] && args+=(--data-urlencode "filter=$filter")
    [[ -n "$category" ]] && args+=(--data-urlencode "category=$category")
    [[ -n "$tag" ]] && args+=(--data-urlencode "tag=$tag")
    [[ -n "$sort" ]] && args+=(--data-urlencode "sort=$sort")
    [[ -n "$limit" ]] && args+=(--data-urlencode "limit=$limit")
    [[ -n "$offset" ]] && args+=(--data-urlencode "offset=$offset")

    api_call GET /api/v2/torrents/info -G ${args[@]+"${args[@]}"}
}

require_hash() {
    [[ $# -ge 1 && -n "$1" ]] || die 2 "缺少种子 hash"
}

cmd_info() {
    require_hash "$@"
    api_call GET /api/v2/torrents/properties -G --data-urlencode "hash=$1"
}

cmd_files() {
    require_hash "$@"
    api_call GET /api/v2/torrents/files -G --data-urlencode "hash=$1"
}

cmd_trackers() {
    require_hash "$@"
    api_call GET /api/v2/torrents/trackers -G --data-urlencode "hash=$1"
}

parse_add_flags() {
    ADD_CATEGORY=""
    ADD_TAGS=""
    ADD_PAUSED="false"
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --category) need_value "$@"; ADD_CATEGORY="$2"; shift 2 ;;
            --tags)     need_value "$@"; ADD_TAGS="$2"; shift 2 ;;
            --paused)   ADD_PAUSED="true"; shift ;;
            *) die 2 "不认识的参数: $1" ;;
        esac
    done
}

check_add_response() {
    case "$1" in
        Fails*|*"Fails."*) die 1 "服务端拒绝添加: ${1:-无响应}" ;;
    esac
}

cmd_add() {
    [[ $# -ge 1 && -n "$1" ]] || die 2 "用法: add <magnet|url> [--category C] [--tags T] [--paused]"
    local url="$1"
    shift
    parse_add_flags "$@"

    local paused_field args resp
    if webapi_at_least_2_11; then
        paused_field="stopped"
    else
        paused_field="paused"
    fi
    args=(-F "urls=$url" -F "$paused_field=$ADD_PAUSED" -F "skip_checking=false")
    [[ -n "$ADD_CATEGORY" ]] && args+=(-F "category=$ADD_CATEGORY")
    [[ -n "$ADD_TAGS" ]] && args+=(-F "tags=$ADD_TAGS")

    resp=$(api_call POST /api/v2/torrents/add ${args[@]+"${args[@]}"}) || exit 1
    check_add_response "$resp"
}

cmd_add_file() {
    [[ $# -ge 1 && -n "$1" ]] || die 2 "用法: add-file <path> [--category C] [--tags T] [--paused]"
    local path="$1"
    shift
    [[ -r "$path" ]] || die 2 "文件不可读: $path"
    parse_add_flags "$@"

    local paused_field args resp
    if webapi_at_least_2_11; then
        paused_field="stopped"
    else
        paused_field="paused"
    fi
    args=(-F "torrents=@$path" -F "$paused_field=$ADD_PAUSED")
    [[ -n "$ADD_CATEGORY" ]] && args+=(-F "category=$ADD_CATEGORY")
    [[ -n "$ADD_TAGS" ]] && args+=(-F "tags=$ADD_TAGS")

    resp=$(api_call POST /api/v2/torrents/add ${args[@]+"${args[@]}"}) || exit 1
    check_add_response "$resp"
}

cmd_pause() {
    require_hash "$@"
    local target endpoint
    target=$(resolve_hashes "$1") || exit 1
    if webapi_at_least_2_11; then
        endpoint=/api/v2/torrents/stop
    else
        endpoint=/api/v2/torrents/pause
    fi
    api_call POST "$endpoint" --data-urlencode "hashes=$target" >/dev/null
}

cmd_resume() {
    require_hash "$@"
    local target endpoint
    target=$(resolve_hashes "$1") || exit 1
    if webapi_at_least_2_11; then
        endpoint=/api/v2/torrents/start
    else
        endpoint=/api/v2/torrents/resume
    fi
    api_call POST "$endpoint" --data-urlencode "hashes=$target" >/dev/null
}

cmd_delete() {
    require_hash "$@"
    local target="$1"
    shift
    local delete_files="false"
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --files) delete_files="true"; shift ;;
            *) die 2 "delete 不认识的参数: $1" ;;
        esac
    done
    [[ "$target" == "all" ]] && die 2 "delete 不接受 all，请逐个给出 hash"

    api_call POST /api/v2/torrents/delete \
        --data-urlencode "hashes=$target" \
        --data-urlencode "deleteFiles=$delete_files" >/dev/null
}

cmd_recheck() {
    require_hash "$@"
    local target
    target=$(resolve_hashes "$1") || exit 1
    api_call POST /api/v2/torrents/recheck \
        --data-urlencode "hashes=$target" >/dev/null
}

cmd_reannounce() {
    require_hash "$@"
    local target
    target=$(resolve_hashes "$1") || exit 1
    api_call POST /api/v2/torrents/reannounce \
        --data-urlencode "hashes=$target" >/dev/null
}

cmd_set_category() {
    [[ $# -ge 2 && -n "$1" && -n "$2" ]] || die 2 "用法: set-category <hash> <category>"
    api_call POST /api/v2/torrents/setCategory \
        --data-urlencode "hashes=$1" \
        --data-urlencode "category=$2" >/dev/null
}

cmd_add_tags() {
    [[ $# -ge 2 && -n "$1" && -n "$2" ]] || die 2 "用法: add-tags <hash> <tags>"
    api_call POST /api/v2/torrents/addTags \
        --data-urlencode "hashes=$1" \
        --data-urlencode "tags=$2" >/dev/null
}

cmd_remove_tags() {
    [[ $# -ge 2 && -n "$1" && -n "$2" ]] || die 2 "用法: remove-tags <hash> <tags>"
    api_call POST /api/v2/torrents/removeTags \
        --data-urlencode "hashes=$1" \
        --data-urlencode "tags=$2" >/dev/null
}

cmd_categories() {
    api_call GET /api/v2/torrents/categories
}

cmd_tags() {
    api_call GET /api/v2/torrents/tags
}

cmd_transfer() {
    api_call GET /api/v2/transfer/info
}

cmd_speedlimit() {
    local down up
    down=$(api_call GET /api/v2/transfer/downloadLimit) || exit 1
    up=$(api_call GET /api/v2/transfer/uploadLimit) || exit 1

    [[ -n "$down" && -n "$up" ]] \
        || die 1 "限速接口返回空值: download=$down upload=$up"
    case "$down$up" in
        *[!0-9]*) die 1 "限速接口返回非数字: download=$down upload=$up" ;;
    esac

    printf '{"download":%s,"upload":%s}\n' "$down" "$up"
}

parse_speed() {
    local raw="$1" num suffix
    case "$raw" in
        '') return 2 ;;
    esac
    suffix="${raw: -1}"
    case "$suffix" in
        K|k|M|m|G|g) num="${raw%?}" ;;
        *) num="$raw"; suffix="" ;;
    esac
    case "$num" in
        ''|*[!0-9]*) return 2 ;;
    esac
    case "$suffix" in
        K|k) printf '%s' $((num * 1024)) ;;
        M|m) printf '%s' $((num * 1024 * 1024)) ;;
        G|g) printf '%s' $((num * 1024 * 1024 * 1024)) ;;
        *) printf '%s' "$num" ;;
    esac
}

cmd_set_speedlimit() {
    local down="" up="" parsed
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --down)
                need_value "$@"
                parsed=$(parse_speed "$2") || die 2 "无效的 --down: $2"
                down="$parsed"; shift 2 ;;
            --up)
                need_value "$@"
                parsed=$(parse_speed "$2") || die 2 "无效的 --up: $2"
                up="$parsed"; shift 2 ;;
            *) die 2 "set-speedlimit 不认识的参数: $1" ;;
        esac
    done

    [[ -n "$down" || -n "$up" ]] || die 2 "至少提供 --down 或 --up"

    if [[ -n "$down" ]]; then
        api_call POST /api/v2/transfer/setDownloadLimit \
            --data-urlencode "limit=$down" >/dev/null
    fi
    if [[ -n "$up" ]]; then
        api_call POST /api/v2/transfer/setUploadLimit \
            --data-urlencode "limit=$up" >/dev/null
    fi
}

cmd_toggle_alt_speed() {
    api_call POST /api/v2/transfer/toggleSpeedLimitsMode >/dev/null
}

cmd_version() {
    api_call GET /api/v2/app/version
}

cmd_webapi_version() {
    api_call GET /api/v2/app/webapiVersion
}

cmd_preferences() {
    api_call GET /api/v2/app/preferences
}

case "${1:-}" in
    -h|--help|help) usage; exit 0 ;;
    "") usage >&2; exit 2 ;;
esac

validate_env

case "$1" in
    list)          shift; cmd_list "$@" ;;
    info)          shift; cmd_info "$@" ;;
    files)         shift; cmd_files "$@" ;;
    trackers)      shift; cmd_trackers "$@" ;;
    add)           shift; cmd_add "$@" ;;
    add-file)      shift; cmd_add_file "$@" ;;
    pause)         shift; cmd_pause "$@" ;;
    resume)        shift; cmd_resume "$@" ;;
    delete)        shift; cmd_delete "$@" ;;
    recheck)       shift; cmd_recheck "$@" ;;
    reannounce)    shift; cmd_reannounce "$@" ;;
    set-category)  shift; cmd_set_category "$@" ;;
    add-tags)      shift; cmd_add_tags "$@" ;;
    remove-tags)   shift; cmd_remove_tags "$@" ;;
    categories)    shift; cmd_categories "$@" ;;
    tags)          shift; cmd_tags "$@" ;;
    transfer)      shift; cmd_transfer "$@" ;;
    speedlimit)    shift; cmd_speedlimit "$@" ;;
    set-speedlimit) shift; cmd_set_speedlimit "$@" ;;
    toggle-alt-speed) shift; cmd_toggle_alt_speed "$@" ;;
    version)       shift; cmd_version "$@" ;;
    webapi-version) shift; cmd_webapi_version "$@" ;;
    preferences)   shift; cmd_preferences "$@" ;;
    *)
        printf 'ERROR: 未知命令: %s\n\n' "$1" >&2
        usage >&2
        exit 2
        ;;
esac
