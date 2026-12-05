#!/usr/bin/env bash
# Debian 12+ / Ubuntu 22.04+. Native Root mode on dedicated Linux VPS.
set -Eeuo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077

APP=/opt/agy-telegram-remote
RELEASES=/opt/agy-telegram-remote-releases
APP_USER='root'
APP_HOME=/root
CONFIG_DIR=/etc/agy-telegram-remote
CONFIG=$CONFIG_DIR/config.env
STATE_BASE=/var/lib/agy-telegram-remote
BACKUPS=/var/backups/agy-telegram-remote
UNIT=/etc/systemd/system/agy-telegram-remote.service
SERVICE='agy-telegram-remote'
UPDATE_UNIT=/etc/systemd/system/agy-telegram-update.service
UPDATE_UNIT_CHANGED=0
BOT_UPDATE=0
REPO=https://github.com/shixiaoheia/agy-telegram-remote.git
RUNTIME_DIR=/run/agy-telegram-remote
INPUT_DIR="$APP_HOME/.agy-telegram-inputs"
AGY_MANAGED_MARKER=$CONFIG_DIR/managed-agy-path
DEPLOY_LOCK_FILE="${DEPLOY_LOCK_FILE:-/run/lock/agy-telegram-remote-deploy.lock}"

REF=main
ENABLE_AUTO=0
HOST_ACCESS=
WRITE_PATHS=
WRITE_PATHS_SET=0
REAUTH=0
RECONFIGURE=0
USE_EXISTING_AGY=0
AGY_PATH_OVERRIDE=
MODE=menu
PURGE=0
NEW_PROXY=0
TRANSACTION=0
COMMITTED=0
SWITCHED=0
CONFIG_CHANGED=0
UNIT_CHANGED=0
COMMIT_CHANGED=0
AGY_MARKER_CHANGED=0
OLD_ACTIVE=0
OLD_ENABLED=0
OLD_TARGET=
LEGACY=
BACKUP=
STAGE=
CANDIDATE=

fail() { printf '\n错误：%s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
=============================================
 Antigravity Telegram Remote 安装与管理脚本
=============================================
用法：
  bash install.sh                         显示安装、更新与卸载菜单
  bash install.sh --menu                  显示管理菜单（安装、更新、彻底卸载、退出）
  bash install.sh --reconfigure           安装/更新并重新询问 Token 与白名单
  bash install.sh --install               👑 极简 Root 模式安装/更新（直接以 root 运行）
  bash install.sh --use-existing-agy      接入已安装的官方 agy，推荐给已装 agy 的用户
  bash install.sh --agy-path /绝对路径/agy  接入指定位置的官方 agy
  bash install.sh --root                  👑 极简 Root 模式安装/更新（快捷别名）
  bash install.sh --enable-auto-approve    更新时明确启用自动审批（跳过权限确认弹窗）
  bash install.sh --full-host-access       启用完整主机 Root 权限与工具自动审批
  bash install.sh --restricted-host-access 恢复 systemd 目录和能力限制
  bash install.sh --write-paths /etc/nginx,/opt/my-app  明确开放指定已有目录的写入权限
  bash install.sh --write-paths ''         清空额外可写目录（普通更新保留原设置）
  bash install.sh --reauth                 重新进入 Google 账号授权流程
  bash install.sh --ref COMMIT_OR_BRANCH   安装/升级指定不可变 Git 提交 SHA 或分支（推荐生产使用 Commit SHA）
  bash install.sh --uninstall              安全卸载服务（仅停止并移除服务，保留数据与配置）
  bash install.sh --uninstall --purge      彻底清理本项目组件（需输入 y 确认）
  bash install.sh --proxy                  添加或更换本项目代理节点
  bash install.sh --diagnose               检查机器人和代理服务状态
  bash install.sh --help                   显示此帮助说明
EOF
}

# This menu only selects a mode. No credentials or system changes happen here.
choose_operation() {
  local choice rc
  echo '============================================='
  echo ' Antigravity Telegram Remote 管理菜单'
  echo '============================================='
  echo '地区提示：Antigravity 仅在 Google 支持的国家或地区提供。'
  echo '例如美国、日本、新加坡在官方名单中；香港目前未列入。'
  echo '完整名单及账号所属地区说明：https://antigravity.google/docs/faq'
  echo '网络出口和账号资格都可能影响使用，代理不能保证开通资格。'
  echo
  if [[ -f "$CONFIG" || -L "$APP" || -f "$APP/.env" ]]; then
    echo '检测到已有安装；更新将保留现有配置。'
    echo '  1) 安装或修复（沿用现有配置）'
    echo '  2) 更新到最新版本（推荐，保留现有配置）'
  else
    echo '未检测到已有安装。已有官方 agy 时推荐选 6，否则选 1。'
    echo '  1) 项目一键安装（含官方 agy）'
    echo '  2) 更新（使用同一部署流程）'
  fi
  echo '  3) 彻底卸载（查看清理范围并确认）'
  echo '  4) 添加或更换代理节点'
  echo '  5) 检查机器人和代理状态'
  echo '  6) 接入已安装的 Google 官方 agy（已装 agy 推荐）'
  echo '  0) 退出'
  echo
  while true; do
    printf '请输入选项 [0/1/2/3/4/5/6]： '
    if IFS= read -r choice; then
      case "$choice" in
        1) MODE=install; return 0 ;;
        # 安装和更新走同一套原子部署流程；更新会自动保留现有配置。
        2) MODE=install; return 0 ;;
        3) MODE=uninstall; PURGE=1; return 0 ;;
        4) MODE=proxy; return 0 ;;
        5) MODE=diagnose; return 0 ;;
        6) MODE=install; USE_EXISTING_AGY=1; return 0 ;;
        0)
          MODE="exit"
          echo '已退出，未开始任何安装或卸载操作。'
          return 0
          ;;
        *) echo '请输入 0 到 6 中的一项，然后回车。' ;;
      esac
    else
      rc=$?
      if [[ "$rc" -eq 1 ]]; then
        MODE="exit"
        echo
        echo '检测到输入结束，已退出，未开始安装或卸载。'
        return 0
      fi
      fail "无法读取菜单选项（read 返回 $rc）。"
    fi
  done
}

choose_initial_proxy() {
  local answer
  echo '如当前网络需要代理，可输入自己的节点链接。节点仅供本项目使用。'
  echo '首次下载项目和代理核心仍需要能访问 GitHub。'
  while true; do
    if ! IFS= read -r -p '现在配置代理节点？[y/n]： ' answer; then echo; return 1; fi
    case "$answer" in
      y|Y) NEW_PROXY=1; return 0 ;;
      n|N) NEW_PROXY=0; return 0 ;;
      *) echo '请输入 y 或 n。' ;;
    esac
  done
}

load_managed_proxy() {
  local env_file="$CONFIG_DIR/proxy.env" port
  if [[ "${1:-}" != allow-pending && ( -e "$CONFIG_DIR/.proxy-transaction.json" || -L "$CONFIG_DIR/.proxy-transaction.json" ) ]]; then
    fail '检测到上次节点切换未完成。请先选择菜单 4 恢复原代理，再继续安装或更新。'
  fi
  [[ -e "$env_file" || -L "$env_file" ]] || return 0
  [[ -f "$env_file" && ! -L "$env_file" && "$(stat -c %u "$env_file")" == 0 ]] \
    || fail '代理环境文件不安全。'
  port="$(/usr/bin/python3 -I - "$env_file" <<'PY'
import os, re, stat, sys
fd = os.open(sys.argv[1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
with os.fdopen(fd, 'rb') as f:
    st = os.fstat(f.fileno())
    if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_nlink != 1 or st.st_mode & 0o077 or st.st_size > 4096:
        sys.exit(1)
    text = f.read(4097).decode('ascii')
m = re.fullmatch(r'HTTP_PROXY=http://127\.0\.0\.1:([0-9]{1,5})\nHTTPS_PROXY=http://127\.0\.0\.1:\1\nhttp_proxy=http://127\.0\.0\.1:\1\nhttps_proxy=http://127\.0\.0\.1:\1\nNO_PROXY=localhost,127\.0\.0\.1,::1\nno_proxy=localhost,127\.0\.0\.1,::1\nALL_PROXY=\nall_proxy=\n', text)
if not m or not 1 <= int(m.group(1)) <= 65535:
    sys.exit(1)
print(m.group(1))
PY
)" || fail '代理环境文件无效，请检查后重试。'
  if ! systemctl is-active --quiet agy-telegram-proxy.service; then
    systemctl start agy-telegram-proxy.service || fail '本项目代理服务未能启动，请先检查或更换节点。'
  fi
  export HTTP_PROXY="http://127.0.0.1:$port" HTTPS_PROXY="http://127.0.0.1:$port"
  export http_proxy="$HTTP_PROXY" https_proxy="$HTTPS_PROXY"
  export NO_PROXY='localhost,127.0.0.1,::1' no_proxy='localhost,127.0.0.1,::1'
  export ALL_PROXY='' all_proxy=''
}

supported_os() {
  local os="$1" version="$2" major minor
  [[ "$version" =~ ^[0-9]+([.][0-9]+)*$ ]] || return 1
  major="${version%%.*}"
  major=$((10#$major))
  case "$os" in
    debian) (( major >= 12 )) ;;
    ubuntu)
      minor=0
      if [[ "$version" == *.* ]]; then
        minor="${version#*.}"; minor="${minor%%.*}"; minor=$((10#$minor))
      fi
      (( major > 22 || (major == 22 && minor >= 4) ))
      ;;
    *) return 1 ;;
  esac
}

supported_arch() {
  case "$1" in
    x86_64|amd64|aarch64|arm64) [[ "$2" == 64 ]] ;;
    *) return 1 ;;
  esac
}

root_dir() {
  local path="$1" mode="${2:-0755}" group="${3:-root}"
  [[ ! -L "$path" ]] || fail "拒绝符号链接目录：$path"
  if [[ -e "$path" ]]; then
    [[ -d "$path" && "$(stat -c %u "$path")" == 0 ]] || fail "目录不受 root 管理：$path"
    local perms
    perms="$(stat -c %a "$path")"
    (( (8#$perms & 0022) == 0 )) || fail "目录可被非 root 修改：$path"
  fi
  install -d -o root -g "$group" -m "$mode" "$path"
}

user_dir() {
  local path="$1"
  if [[ -e "$path" && ! -d "$path" ]]; then
    fail "已有运行路径不是目录：$path"
  fi
  if [[ -L "$path" ]]; then
    fail "已有运行路径是符号链接：$path"
  fi
  if [[ -d "$path" ]]; then
    [[ "$(stat -c %u "$path")" == 0 ]] || fail "已有运行目录并非 root 所有：$path"
  else
    install -d -o root -g root -m 0700 "$path"
  fi
}

acquire_deploy_lock() {
  local lock_dir
  lock_dir="$(dirname -- "$DEPLOY_LOCK_FILE")"
  [[ -d "$lock_dir" && ! -L "$lock_dir" ]] || fail "锁定目录异常：$lock_dir"
  if [[ "$EUID" -eq 0 ]]; then
    [[ "$(stat -c %u "$lock_dir")" == 0 ]] || fail "锁定目录不受 root 管理：$lock_dir"
  fi
  [[ ! -L "$DEPLOY_LOCK_FILE" ]] || fail "锁定文件是符号链接：$DEPLOY_LOCK_FILE"
  exec 9>>"$DEPLOY_LOCK_FILE"
  chmod 0600 "$DEPLOY_LOCK_FILE" 2>/dev/null || true
  if ! flock -n 9; then
    fail "已有安装、更新或卸载进程正在运行，请等待其完成。"
  fi
}

as_user() {
  env -i \
    HOME="$APP_HOME" USER="root" LOGNAME="root" \
    PATH="$APP_HOME/.local/bin:/usr/local/bin:/usr/bin:/bin" LANG=C.UTF-8 \
    TERM="${TERM:-xterm-256color}" \
    SSH_CONNECTION="${SSH_CONNECTION-}" SSH_CLIENT="${SSH_CLIENT-}" SSH_TTY="${SSH_TTY-}" \
    HTTP_PROXY="${HTTP_PROXY-}" HTTPS_PROXY="${HTTPS_PROXY-}" ALL_PROXY="${ALL_PROXY-}" NO_PROXY="${NO_PROXY-}" \
    http_proxy="${http_proxy-}" https_proxy="${https_proxy-}" all_proxy="${all_proxy-}" no_proxy="${no_proxy-}" \
    "$@"
}

run_offline_tests() (
  local stage="$1"
  command -v runuser >/dev/null || fail '缺少非 root 自检工具 runuser；未停止旧服务。'
  id -u nobody >/dev/null 2>&1 || fail '缺少 nobody 自检账户；未停止旧服务。'
  cd -- "$stage"
  # Tests and their child processes must not read the operator's SSH terminal
  # or consume answers intended for the installer menu.
  runuser -u nobody -- /usr/bin/env -i \
    HOME=/nonexistent USER=nobody LOGNAME=nobody PATH=/usr/bin:/bin \
    LANG=C.UTF-8 TERM=dumb \
    /usr/bin/python3 -I -B -m unittest discover -s "$stage/tests" -q </dev/null
)

report_service_state() {
  local state
  if ! state="$(systemctl show "$SERVICE" -p ActiveState --value 2>/dev/null)"; then
    state='unknown'
  fi
  case "$state" in
    active) echo '当前服务状态：运行中。' >&2 ;;
    inactive) echo '当前服务状态：未运行。' >&2 ;;
    failed) echo '当前服务状态：启动失败，请查看服务日志。' >&2 ;;
    *) echo '当前服务状态：无法确认，请检查 systemctl 状态。' >&2 ;;
  esac
  echo "查看状态：systemctl status $SERVICE --no-pager；查看日志：journalctl -u $SERVICE -n 100 --no-pager" >&2
}

rollback() {
  echo '部署未通过验证，正在恢复旧配置、旧服务和旧程序入口……' >&2
  systemctl stop "$SERVICE" >/dev/null 2>&1 || true
  if [[ "$COMMIT_CHANGED" == 1 ]]; then
    if [[ -f "$BACKUP/current_commit" ]]; then
      cp -p -- "$BACKUP/current_commit" "$CONFIG_DIR/current_commit"
    else
      rm -f -- "$CONFIG_DIR/current_commit"
    fi
  fi
  if [[ "$AGY_MARKER_CHANGED" == 1 ]]; then
    if [[ -f "$BACKUP/managed-agy-path" ]]; then
      cp -p -- "$BACKUP/managed-agy-path" "$AGY_MANAGED_MARKER"
    else
      rm -f -- "$AGY_MANAGED_MARKER"
    fi
  fi
  if [[ "$SWITCHED" == 1 ]]; then
    [[ ! -L "$APP" ]] || rm -f -- "$APP"
    if [[ -n "$LEGACY" && -d "$LEGACY" && ! -e "$APP" ]]; then
      mv -- "$LEGACY" "$APP"
    elif [[ -n "$OLD_TARGET" && ! -e "$APP" ]]; then
      ln -s -- "$OLD_TARGET" "$APP"
    fi
  fi
  if [[ "$CONFIG_CHANGED" == 1 ]]; then
    if [[ -f "$BACKUP/config.env" ]]; then
      cp -p -- "$BACKUP/config.env" "$CONFIG"
    else
      rm -f -- "$CONFIG"
    fi
  fi
  if [[ "$UNIT_CHANGED" == 1 ]]; then
    if [[ -f "$BACKUP/service" ]]; then
      cp -p -- "$BACKUP/service" "$UNIT"
    else
      rm -f -- "$UNIT"
    fi
  fi
  if [[ "$UPDATE_UNIT_CHANGED" == 1 ]]; then
    if [[ -f "$BACKUP/update-service" ]]; then
      cp -p -- "$BACKUP/update-service" "$UPDATE_UNIT"
    else
      rm -f -- "$UPDATE_UNIT"
    fi
  fi
  systemctl daemon-reload || true
  if [[ "$OLD_ENABLED" == 1 ]]; then
    systemctl enable "$SERVICE" >/dev/null 2>&1 || true
  else
    systemctl disable "$SERVICE" >/dev/null 2>&1 || true
  fi
  if [[ "$OLD_ACTIVE" == 1 ]]; then
    systemctl restart "$SERVICE" || echo '旧服务恢复启动失败，请人工检查。' >&2
  fi
  echo '已尝试回退；依赖安装、Google 登录及已经发生的任务修改不会被撤销。' >&2
  report_service_state
}

write_commit_record() {
  local commit="$1" marker="$CONFIG_DIR/current_commit" temporary
  [[ ! -L "$marker" && ( ! -e "$marker" || -f "$marker" ) ]] \
    || fail '版本记录文件类型异常。'
  temporary="$(mktemp "$CONFIG_DIR/.current-commit-XXXXXXXX")" || return 1
  if ! printf '%s\n' "$commit" > "$temporary" || ! chmod 0600 "$temporary"; then
    rm -f -- "$temporary"
    return 1
  fi
  COMMIT_CHANGED=1
  if ! mv -f -- "$temporary" "$marker"; then
    rm -f -- "$temporary"
    return 1
  fi
}

# Install a separate updater cgroup so stopping the bot cannot kill deployment.
install_update_unit() {
  local release="$1"
  [[ ! -L "$UPDATE_UNIT" ]] || fail '更新服务文件是符号链接。'
  if [[ -e "$UPDATE_UNIT" ]]; then
    [[ -f "$UPDATE_UNIT" && "$(stat -c %u "$UPDATE_UNIT")" == 0 ]] || fail '更新服务文件不受 root 管理。'
    head -n 1 "$UPDATE_UNIT" | grep -Fxq '# Managed by agy-telegram-remote; do not edit.' \
      || fail '更新服务文件并非本项目管理，请先人工检查。'
    cp -p -- "$UPDATE_UNIT" "$BACKUP/update-service"
  fi
  if [[ -f "$release/updater.py" ]]; then
    /usr/bin/python3 -E -s -B "$release/updater.py" unit > "$BACKUP/new-update.service"
    UPDATE_UNIT_CHANGED=1
    install -o root -g root -m 0644 "$BACKUP/new-update.service" "$UPDATE_UNIT"
  elif [[ -f "$UPDATE_UNIT" ]]; then
    UPDATE_UNIT_CHANGED=1
    rm -f -- "$UPDATE_UNIT"
  fi
}

validate_bot_update() {
  [[ "$EUID" == 0 && "$MODE" == install && "$REF" =~ ^[0-9a-f]{40}$ ]] \
    || fail '机器人更新必须由 root 使用固定提交执行。'
  [[ "$REAUTH" == 0 && "$RECONFIGURE" == 0 && "$ENABLE_AUTO" == 0 && -z "$HOST_ACCESS" && "$WRITE_PATHS_SET" == 0 && "$USE_EXISTING_AGY" == 0 ]] \
    || fail '机器人更新不能更改账号、权限或配置。'
  [[ -f "$CONFIG" && ! -L "$CONFIG" && -L "$APP" && -f "$UNIT" && ! -L "$UNIT" ]] \
    || fail '机器人更新需要完整的已有托管安装。'
}

on_exit() {
  local rc=$?
  trap - EXIT INT TERM
  set +e
  if [[ "$TRANSACTION" == 1 && "$COMMITTED" == 0 ]]; then
    rollback
    (( rc != 0 )) || rc=1
  elif (( rc != 0 )) && [[ "$COMMITTED" == 0 ]]; then
    echo '尚未进入服务切换阶段；安装器未停止旧服务。' >&2
    report_service_state
  fi
  if [[ -n "$CANDIDATE" && -f "$CANDIDATE" ]]; then
    rm -f -- "$CANDIDATE"
  fi
  exit "$rc"
}

find_input_dir() {
  # Parse configuration as data; never execute an old checkout or source its env file.
  local source_config=''
  [[ ! -L "$CONFIG" ]] || fail '配置文件是符号链接，无法安全确认附件目录。'
  if [[ -f "$CONFIG" ]]; then
    source_config="$CONFIG"
  elif [[ ! -L "$APP" && -f "$APP/.env" ]]; then
    source_config="$APP/.env"
  fi
  /usr/bin/python3 -I - "$source_config" "$APP_HOME" <<'PY'
import os, re, shlex, stat, sys
from pathlib import Path
try:
    config, home_arg = sys.argv[1:]
    home = Path(home_arg)
    work = home
    if config:
        fd = os.open(config, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 65536:
                raise ValueError('unsafe config')
            content = stream.read(65537).decode('utf-8-sig')
        found = []
        for line in content.splitlines():
            line = line.strip()
            if line.startswith('export '):
                line = line[7:].lstrip()
            key, sep, value = line.partition('=')
            if sep and key.strip() == 'AGY_WORKSPACE':
                value = value.strip()
                if value.startswith(("'", '"')):
                    parts = shlex.split(value, comments=True, posix=True)
                    if len(parts) != 1:
                        raise ValueError('bad workspace')
                    value = parts[0]
                else:
                    value = re.split(r'\s+#', value, maxsplit=1)[0].rstrip()
                found.append(value)
        if len(found) > 1:
            raise ValueError('duplicate workspace')
        if found:
            work = Path(found[0])
    if not re.fullmatch(r'/[A-Za-z0-9._/-]+', str(work)) or '..' in work.parts:
        raise ValueError('bad workspace')
    if work != home and home not in work.parents:
        raise ValueError('workspace outside home')
    current = home
    for part in ((), *[(p,) for p in work.relative_to(home).parts], ('.agy-telegram-inputs',)):
        if part:
            current = current / part[0]
        if os.path.lexists(current):
            info = os.lstat(current)
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022:
                raise ValueError('unsafe directory')
    print(current)
except (OSError, UnicodeError, ValueError):
    print('无法安全识别附件目录，请检查配置和路径后重试。', file=sys.stderr)
    sys.exit(1)
PY
}

confirm_service_stop() {
  local pid children answer
  pid="$(systemctl show "$SERVICE" -p MainPID --value 2>/dev/null || true)"
  children=''
  if [[ ! "$pid" =~ ^[1-9][0-9]*$ || ! -r "/proc/$pid/task/$pid/children" ]]; then
    echo '无法确认服务子进程状态，可能有任务正在运行。'
  else
    IFS= read -r children < "/proc/$pid/task/$pid/children" || true
    if [[ -n "$children" ]]; then
      echo '检测到服务子进程，可能有任务或模型检测正在运行。'
    else
      echo '未检测到服务子进程；仍可能有正在准备或新开始的任务。'
    fi
  fi
  echo '更新将停止服务，中断的任务不会自动重跑，已产生的修改不会撤销。'
  while true; do
    if ! IFS= read -r -p '继续更新？[y/n]： ' answer; then echo; return 1; fi
    case "$answer" in
      y|Y) return 0 ;;
      n|N) return 1 ;;
      *) echo '请输入 y 或 n。' ;;
    esac
  done
}

# Reuse only a compatible, root-owned immutable release. Older installations
# download a clean helper, using the current managed proxy when available.
installed_proxy_helper() {
  local release unsafe required
  [[ -L "$APP" && ! -L "$RELEASES" ]] || return 1
  release="$(readlink -f -- "$APP")"
  [[ "$release" == "$RELEASES/"* && -d "$release" && "$(stat -c %u "$release")" == 0 ]] || return 1
  for required in proxy_manager.py proxy_node.py manage.py agy_runner.py settings.py state_store.py telegram_api.py; do
    [[ -f "$release/$required" && ! -L "$release/$required" ]] || return 1
  done
  grep -Fxq 'PROXY_RECOVERY_VERSION = 1' "$release/proxy_manager.py" || return 1
  unsafe="$(find "$release" -path "$release/.git" -prune -o \( -type l -o ! -user root -o -perm /022 \) -print -quit)"
  [[ -z "$unsafe" ]] || return 1
  printf '%s\n' "$release"
}

run_proxy_setup() (
  local proxy_stage commit installed answer installed_commit
  if installed="$(installed_proxy_helper)"; then
    installed_commit=''
    if [[ -f "$installed/.commit" && ! -L "$installed/.commit" ]]; then
      IFS= read -r installed_commit < "$installed/.commit" || true
      [[ "$installed_commit" =~ ^[0-9a-f]{40}$ ]] || installed_commit=''
    fi
    echo "已安装的代理管理程序版本：${installed_commit:-未知}（可离线使用）。"
    while true; do
      if ! IFS= read -r -p '下载所选版本的代理管理程序？[y/N]： ' answer; then answer='n'; echo; fi
      case "$answer" in
        ''|n|N)
          echo '使用已安装的安全代理管理程序。'
          execute_proxy_helper "$installed"
          return
          ;;
        y|Y)
          echo '将下载代理管理程序；若网络失败，可重新进入菜单 4 使用已安装版本。'
          break
          ;;
        *) echo '请输入 y 或 n，直接回车使用已安装版本。' ;;
      esac
    done
  fi
  command -v git >/dev/null || fail '配置节点需要 git；请先安装 git 并确保能访问 GitHub。'
  # Existing service environments are not inherited by an SSH shell. Reuse
  # the managed proxy for the bootstrap if it is currently running.
  if [[ -f "$CONFIG_DIR/proxy.env" && ! -L "$CONFIG_DIR/proxy.env" ]] \
      && systemctl is-active --quiet agy-telegram-proxy.service 2>/dev/null; then
    load_managed_proxy allow-pending
    echo '下载代理管理程序时使用当前节点。'
  fi
  root_dir "$RELEASES"
  proxy_stage="$(mktemp -d "$RELEASES/.proxy-stage-XXXXXXXX")"
  trap 'rm -rf -- "$proxy_stage"' EXIT
  git -c core.hooksPath=/dev/null init -q "$proxy_stage"
  git -c core.hooksPath=/dev/null -c protocol.file.allow=never -C "$proxy_stage" \
    fetch -q --depth=1 "$REPO" "$REF"
  git -c core.hooksPath=/dev/null -C "$proxy_stage" checkout -q --detach FETCH_HEAD
  commit="$(git -C "$proxy_stage" rev-parse HEAD)"
  [[ "$commit" =~ ^[0-9a-f]{40}$ ]] || fail '无法确认代理管理程序版本。'
  [[ -z "$(find "$proxy_stage" -path "$proxy_stage/.git" -prune -o -type l -print -quit)" ]] \
    || fail '代理管理程序含符号链接，已停止。'
  rm -rf -- "$proxy_stage/.git"
  find "$proxy_stage" -type d -exec chmod 0755 {} +
  find "$proxy_stage" -type f -exec chmod 0644 {} +
  validate_release_files "$proxy_stage"
  [[ -f "$proxy_stage/proxy_manager.py" && -f "$proxy_stage/proxy_node.py" ]] \
    || fail '所选版本不支持代理节点。'
  echo "代理管理程序版本：$commit"
  execute_proxy_helper "$proxy_stage"
)

execute_proxy_helper() {
  /usr/bin/python3 -E -s -B "$1/proxy_manager.py"
}

diagnose() {
  local state pid invocation log
  state="$(systemctl is-active "$SERVICE" 2>/dev/null || true)"
  pid="$(systemctl show "$SERVICE" -p MainPID --value 2>/dev/null || true)"
  invocation="$(systemctl show "$SERVICE" -p InvocationID --value 2>/dev/null || true)"
  echo "机器人服务状态：${state:-未知}"
  if [[ -e "$CONFIG_DIR/proxy.json" || -e "$CONFIG_DIR/proxy.env" ]]; then
    if systemctl is-active --quiet agy-telegram-proxy.service 2>/dev/null; then
      echo '项目代理服务：运行中。'
    else
      echo '项目代理服务：未运行；请检查代理服务及菜单 4 的节点配置。'
    fi
  else
    echo '项目代理：未检测到项目管理的配置。'
  fi
  if [[ "$state" == active && "$pid" =~ ^[1-9][0-9]*$ && -f "$APP/manage.py" ]]; then
    if /usr/bin/python3 -E -s -B "$APP/manage.py" check-health \
      --file /run/agy-telegram-remote/ready.json --pid "$pid" >/dev/null 2>&1; then
      echo 'Telegram 轮询：近期正常。'
    else
      echo 'Telegram 轮询：暂未确认，请检查服务日志和网络。'
    fi
  fi
  if [[ "$invocation" =~ ^[0-9a-f]{32}$ ]] && command -v journalctl >/dev/null; then
    log="$(journalctl -u "$SERVICE" "_SYSTEMD_INVOCATION_ID=$invocation" --no-pager -o cat 2>/dev/null || true)"
    if [[ "$state" != active && "$log" == *'startup_or_poll_failed: Telegram code=409'* ]]; then
      echo 'Telegram 409：同一机器人可能有其他实例正在接收消息；请检查其他设备，避免反复启动。'
    elif [[ "$state" != active && ( "$log" == *'startup_or_poll_failed: Telegram code=401'* || "$log" == *'startup_or_poll_failed: Telegram code=403'* ) ]]; then
      echo 'Telegram 授权失败：请检查机器人 Token 和 BotFather 中的状态。'
    elif [[ "$state" != active && "$log" == *'startup_failed: managed proxy unavailable or not loaded'* ]]; then
      echo '项目代理未就绪或未加载：请检查代理服务、节点配置及服务配置文件。'
    fi
    if [[ "$log" == *'startup_backlog_discarded:'* ]]; then
      echo '本次启动时丢弃了离线期间的积压消息；这些消息不会自动执行。'
    fi
  fi
  echo '日志命令：journalctl -u agy-telegram-remote -n 80 --no-pager'
}

needs_auth() {
  [[ "$1" -eq 10 || "$2" == 1 || "$3" == 1 ]]
}

check_existing_agy() {
  local path="$1" owner perms
  [[ -f "$path" && -x "$path" ]] || fail '找不到可以执行的官方 agy。请先安装到 root 账户，或用 --agy-path 指定绝对路径。'
  while [[ "$path" != / ]]; do
    [[ ! -L "$path" ]] || fail '接入的 agy 路径不能包含符号链接，请指定实际的官方二进制文件。'
    owner="$(stat -c %u -- "$path")"
    perms="$(stat -c %a -- "$path")"
    [[ "$owner" == 0 ]] && (( (8#$perms & 0022) == 0 )) \
      || fail '接入的 agy 及其目录必须由 root 管理，且仅 root 可写。'
    path="${path%/*}"
    path="${path:-/}"
  done
}

validate_release_files() {
  local stage="$1" required
  for required in bot.py settings.py state_store.py telegram_api.py telegram_formatting.py agy_runner.py manage.py; do
    [[ -f "$stage/$required" ]] || fail "所选提交缺少 $required；请先上传完整新版。"
  done
  # Older releases embedded command handlers in bot.py and legitimately lack
  # this module. Require it only when the selected release imports it.
  if grep -Eq '^[[:space:]]*(from[[:space:]]+command_handlers[[:space:]]+import|import[[:space:]]+command_handlers([[:space:]]|$))' "$stage/bot.py"; then
    [[ -f "$stage/command_handlers.py" ]] || fail '所选提交缺少 command_handlers.py。'
  fi
  if grep -Eq '^[[:space:]]*(from[[:space:]]+proxy_manager[[:space:]]+import|import[[:space:]]+proxy_manager([[:space:]]|$))' "$stage/bot.py"; then
    [[ -f "$stage/proxy_manager.py" && -f "$stage/proxy_node.py" ]] || fail '所选提交缺少代理启动检查所需文件。'
  fi
  if grep -Eq '^[[:space:]]*(from[[:space:]]+i18n[[:space:]]+import|import[[:space:]]+i18n([[:space:]]|$))' "$stage/bot.py"; then
    [[ -f "$stage/i18n.py" ]] || fail '所选提交缺少界面语言所需文件。'
  fi
  if grep -Eq '^[[:space:]]*(from[[:space:]]+updater[[:space:]]+import|import[[:space:]]+updater([[:space:]]|$))' "$stage/bot.py"; then
    [[ -f "$stage/updater.py" ]] || fail '所选提交缺少机器人更新所需文件。'
  fi
}

uninstall() {
  local answer managed_agy='' directory configured_input='' managed_proxy=0 managed_engine=0 managed_drop=0
  local systemd_dir
  systemd_dir="$(dirname -- "$UNIT")"
  local proxy_unit="$systemd_dir/agy-telegram-proxy.service"
  local proxy_drop="$systemd_dir/agy-telegram-remote.service.d/90-agy-managed-proxy.conf"
  local proxy_engine
  proxy_engine="$(dirname -- "$APP")/agy-telegram-remote-proxy"
  local UPDATE_UNIT="$systemd_dir/agy-telegram-update.service"
  [[ ! -L "$proxy_unit" && ! -L "$(dirname -- "$proxy_drop")" && ! -L "$proxy_drop" && ! -L "$proxy_engine" ]] \
    || fail '代理相关路径是符号链接，请人工检查。'
  if [[ -f "$proxy_unit" ]] && head -n 1 "$proxy_unit" | grep -Fxq '# Managed by agy-telegram-remote; do not edit.'; then
    [[ "$(stat -c %u "$proxy_unit")" == 0 ]] || fail '代理服务文件不受 root 管理。'
    managed_proxy=1
  fi
  if [[ -f "$proxy_drop" ]] && head -n 1 "$proxy_drop" | grep -Fxq '# Managed by agy-telegram-remote; do not edit.'; then
    [[ "$(stat -c %u "$proxy_drop")" == 0 ]] || fail '代理服务配置不受 root 管理。'
    managed_drop=1
  fi
  if [[ "$managed_proxy" == 1 && -e "$proxy_drop" && "$managed_drop" == 0 ]]; then
    fail '代理服务配置并非本项目管理，请人工检查。'
  fi
  if [[ -d "$proxy_engine" ]]; then
    [[ ! -L "$proxy_engine/.agy-managed" ]] || fail '代理核心标记是符号链接。'
    if [[ -f "$proxy_engine/.agy-managed" && "$(stat -c %u "$proxy_engine")" == 0 \
          && "$(stat -c %u "$proxy_engine/.agy-managed")" == 0 ]] \
          && [[ "$(cat "$proxy_engine/.agy-managed")" == 'agy-telegram-proxy-v1' ]]; then
      local engine_perms marker_perms
      engine_perms="$(stat -c %a "$proxy_engine")"
      marker_perms="$(stat -c %a "$proxy_engine/.agy-managed")"
      (( (8#$engine_perms & 0022) == 0 && (8#$marker_perms & 0077) == 0 )) \
        || fail '代理核心目录或标记权限不安全。'
      managed_engine=1
    fi
    [[ "$managed_proxy" == 0 || "$managed_engine" == 1 ]] || fail '代理核心目录并非本项目管理。'
  fi
  if [[ "$PURGE" == 1 ]]; then
    configured_input="$(find_input_dir)" || fail '未能安全确认附件清理范围；未停止服务。'
    if [[ -f "$AGY_MANAGED_MARKER" && ! -L "$AGY_MANAGED_MARKER" ]]; then
      IFS= read -r managed_agy < "$AGY_MANAGED_MARKER" || true
      [[ "$managed_agy" == "$APP_HOME/.local/bin/agy" ]] || managed_agy=''
    fi
    echo '将删除服务、程序、配置、任务记录、备份、运行文件和 Bot 临时附件。'
    [[ "$managed_proxy" == 0 ]] || echo '还将删除本项目管理的代理服务、节点凭据及代理核心。'
    if [[ -n "$managed_agy" ]]; then
      echo '还将删除本安装器安装的 agy 和对应的 Google 登录资料。'
    else
      echo '将保留独立安装或来源不明的 agy 与 Google 登录资料。'
    fi
    echo '保留工作目录及用户文件、systemd 自定义配置、系统日志和 BotFather 中的 Bot。'
    echo "将清理附件目录：$configured_input"
    [[ "$configured_input" == "$INPUT_DIR" ]] || echo "也将清理默认附件目录：$INPUT_DIR"
  else
    echo '将移除 systemd 服务；程序、配置、工作目录及 Google 登录会保留。'
  fi
  while true; do
    if ! IFS= read -r -p '确认继续？[y/n]： ' answer; then
      echo; echo '已取消，没有卸载任何内容。'; return 0
    fi
    case "$answer" in
      y|Y) break ;;
      n|N) echo '已取消，没有卸载任何内容。'; return 0 ;;
      *) echo '请输入 y 或 n。' ;;
    esac
  done
  [[ ! -L "$UNIT" ]] || fail "服务文件是链接，请人工检查。"
  if [[ "$PURGE" == 1 ]]; then
    for directory in "$RELEASES" "$CONFIG_DIR" "$STATE_BASE" "$BACKUPS" "$RUNTIME_DIR" "$INPUT_DIR" "$configured_input"; do
      [[ ! -L "$directory" ]] || fail "拒绝清理符号链接：$directory"
    done
    if [[ -n "$managed_agy" ]]; then
      for directory in "$APP_HOME/.local" "$APP_HOME/.local/bin" "$managed_agy" "$APP_HOME/.gemini" "$APP_HOME/.gemini/antigravity-cli"; do
        [[ ! -L "$directory" ]] || fail "拒绝清理符号链接：$directory"
      done
    fi
  fi
  local managed_update=0
  if [[ -e "$UPDATE_UNIT" || -L "$UPDATE_UNIT" ]]; then
    [[ -f "$UPDATE_UNIT" && ! -L "$UPDATE_UNIT" && "$(stat -c %u "$UPDATE_UNIT")" == 0 ]] \
      || fail '更新服务文件类型异常；未停止服务。'
    head -n 1 "$UPDATE_UNIT" | grep -Fxq '# Managed by agy-telegram-remote; do not edit.' \
      || fail '更新服务不是本项目管理；未停止服务。'
    managed_update=1
  fi
  systemctl disable --now "$SERVICE" >/dev/null 2>&1 || true
  if systemctl is-active --quiet "$SERVICE" 2>/dev/null; then
    fail '服务未能停止；未移除服务文件。'
  fi
  if [[ "$managed_proxy" == 1 ]]; then
    systemctl disable --now agy-telegram-proxy.service >/dev/null 2>&1 || true
    if systemctl is-active --quiet agy-telegram-proxy.service 2>/dev/null; then
      fail '代理服务未能停止，请人工检查。'
    fi
    if [[ "$PURGE" == 1 ]]; then
      rm -f -- "$proxy_unit"
    fi
  fi
  if [[ "$PURGE" == 1 ]]; then
    [[ "$managed_drop" == 0 ]] || rm -f -- "$proxy_drop"
    [[ "$managed_engine" == 0 ]] || rm -rf -- "$proxy_engine"
  fi
  if [[ "$managed_update" == 1 ]]; then
    systemctl stop agy-telegram-update.service >/dev/null 2>&1 || true
    rm -f -- "$UPDATE_UNIT"
  fi
  rm -f -- "$UNIT"
  systemctl daemon-reload
  if [[ "$PURGE" == 0 ]]; then
    echo '服务已移除，所有程序和数据保留。'
    return
  fi
  rm -rf -- "$APP" "$RELEASES" "$CONFIG_DIR" "$STATE_BASE" "$BACKUPS" "$RUNTIME_DIR" "$INPUT_DIR" "$configured_input"
  if [[ -n "$managed_agy" ]]; then
    rm -f -- "$managed_agy"
    rm -rf -- "$APP_HOME/.gemini/antigravity-cli"
  fi
  systemctl reset-failed "$SERVICE" >/dev/null 2>&1 || true
  echo '清理完成。为保证操作互斥，保留不含凭据的部署锁文件。'
}

main() {
  local original_args=("$@")
  local direct_install=0
  while (( $# )); do
    case "$1" in
      --help|-h) usage; return ;;
      --menu) : ;;
      --reconfigure) RECONFIGURE=1; direct_install=1 ;;
      --install|--root) MODE=install; direct_install=1 ;;
      --use-existing-agy) USE_EXISTING_AGY=1; direct_install=1 ;;
      --agy-path)
        [[ $# -ge 2 && "$2" == /* ]] || fail '--agy-path 需要官方 agy 的绝对路径。'
        AGY_PATH_OVERRIDE="$2"; USE_EXISTING_AGY=1; direct_install=1; shift
        ;;
      --enable-auto-approve) ENABLE_AUTO=1; direct_install=1 ;;
      --full-host-access) HOST_ACCESS=full; ENABLE_AUTO=1; direct_install=1 ;;
      --restricted-host-access) HOST_ACCESS=restricted; direct_install=1 ;;
      --write-paths)
        (( $# >= 2 )) || fail '--write-paths 缺少值。'
        WRITE_PATHS="$2"; WRITE_PATHS_SET=1; shift
        direct_install=1
        ;;
      --reauth) REAUTH=1; direct_install=1 ;;
      --bot-update) BOT_UPDATE=1; MODE=install; direct_install=1 ;;
      --uninstall) MODE=uninstall ;;
      --proxy) MODE=proxy ;;
      --diagnose) MODE=diagnose ;;
      --purge) PURGE=1 ;;
      --ref)
        (( $# >= 2 )) || fail '--ref 缺少值。'
        REF="$2"; shift
        direct_install=1
        [[ "$REF" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]*$ && "$REF" != *..* ]] || fail '非法 Git ref。'
        ;;
      *) fail "未知参数：$1" ;;
    esac
    shift
  done
  # Explicit modes bypass the menu; bare invocation always displays it.
  if [[ "$MODE" == menu && "$direct_install" == 1 ]]; then
    MODE=install
  fi
  [[ "$MODE" == uninstall || "$PURGE" == 0 ]] || fail '--purge 必须与 --uninstall 一起使用。'
  [[ "$MODE" == install || "$USE_EXISTING_AGY" == 0 ]] || fail '接入官方 agy 仅用于安装或更新。'
  if [[ "$BOT_UPDATE" == 1 ]]; then
    validate_bot_update
  else
    [[ -t 0 && -t 1 ]] || fail '请在可交互 SSH 终端运行，不要把脚本通过管道传给 bash。'
  fi
  if [[ "$MODE" == menu ]]; then
    choose_operation
  fi
  [[ "$MODE" != exit ]] || return 0
  if [[ "$EUID" -ne 0 ]]; then
    command -v sudo >/dev/null || fail '请使用 root 或具备 sudo 权限的账户。'
    local selected_args=()
    [[ "$PURGE" == 0 ]] || selected_args+=(--purge)
    [[ "$USE_EXISTING_AGY" == 0 ]] || selected_args+=(--use-existing-agy)
    exec sudo /usr/bin/env SSH_CONNECTION="${SSH_CONNECTION-}" SSH_CLIENT="${SSH_CLIENT-}" SSH_TTY="${SSH_TTY-}" \
      /bin/bash "$0" "${original_args[@]}" "${selected_args[@]}" "--$MODE"
  fi
  [[ -r /etc/os-release ]] || fail '无法识别系统。'
  # Only the system-owned OS descriptor is sourced. Never source a .env file.
  . /etc/os-release
  acquire_deploy_lock
  supported_os "$ID" "$VERSION_ID" || fail '仅支持 Debian 12+ / Ubuntu 22.04+。'
  [[ -d /run/systemd/system ]] || fail '需要正在运行的 systemd（不支持普通容器或 Alpine）。'
  systemctl show-environment >/dev/null || fail '无法连接 systemd。'
  if [[ "$MODE" == uninstall ]]; then
    uninstall
    return
  fi
  if [[ "$MODE" == proxy ]]; then
    if systemctl is-active --quiet "$SERVICE" 2>/dev/null && ! confirm_service_stop; then
      echo '已取消更换节点，原服务保持运行。'
      return 0
    fi
    run_proxy_setup
    return
  fi
  if [[ "$MODE" == diagnose ]]; then
    diagnose
    return
  fi
  supported_arch "$(uname -m)" "$(getconf LONG_BIT)" || fail 'Bot 和官方 agy 需要 64 位 x86-64 或 ARM64 Linux。'

  load_managed_proxy
  if [[ ! -e "$CONFIG" && ! -L "$APP" && ! -f "$APP/.env" && ! -f "$CONFIG_DIR/proxy.env" ]]; then
    choose_initial_proxy || fail '已取消安装。'
  fi

  trap on_exit EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  echo '============================================='
  echo ' Antigravity Telegram Remote 极简一键安装向导'
  echo '============================================='
  echo '地区提示：美国、日本、新加坡等在 Antigravity 官方支持名单内；香港目前未列入。'
  echo '请查看 https://antigravity.google/docs/faq 了解完整名单及账号资格。'
  echo '👑 运行模式：个人 VPS 极简 Root 模式（运行账户: root，工作目录: /root）'
  echo '⚡ 特性支持：默认开启自动审批（无头运行不挂起），仅供信任的白名单用户使用。'
  echo '📦 正在准备系统依赖与核心运行环境……'
  if [[ "$BOT_UPDATE" == 0 ]]; then
  apt-get update -y
  DEBIAN_FRONTEND=noninteractive apt-get install -y \
    python3 git curl ca-certificates procps util-linux
  fi
  /usr/bin/python3 -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
    || fail '需要 Python 3.10+。'
  user_dir "$APP_HOME"
  root_dir "$RELEASES"
  root_dir "$BACKUPS" 0700
  root_dir "$CONFIG_DIR" 0700 root

  [[ ! -L "$CONFIG" && ! -L "$UNIT" ]] || fail '配置或服务文件是符号链接。'
  [[ ! -L "$CONFIG_DIR/current_commit" && ( ! -e "$CONFIG_DIR/current_commit" || -f "$CONFIG_DIR/current_commit" ) ]] \
    || fail '版本记录文件类型异常。'
  [[ ! -L "$AGY_MANAGED_MARKER" && ( ! -e "$AGY_MANAGED_MARKER" || -f "$AGY_MANAGED_MARKER" ) ]] \
    || fail 'agy 安装来源记录的文件类型异常。'
  if [[ -L "$APP" ]]; then
    OLD_TARGET="$(readlink -f -- "$APP")"
    [[ "$OLD_TARGET" == "$RELEASES/"* && -d "$OLD_TARGET" ]] || fail '程序入口指向未知位置。'
    [[ "$(stat -c %u "$OLD_TARGET")" == 0 ]] || fail '旧发布目录并非 root 所有。'
  elif [[ -e "$APP" ]]; then
    [[ -d "$APP" && -f "$APP/bot.py" && -f "$APP/.env" && ! -L "$APP/.env" ]] \
      || fail '已有程序目录无法安全识别为旧版安装。'
  fi

  STAGE="$(mktemp -d "$RELEASES/.stage-XXXXXXXX")"
  chmod 0755 "$STAGE"
  git -c core.hooksPath=/dev/null init -q "$STAGE"
  git -c core.hooksPath=/dev/null -c protocol.file.allow=never -C "$STAGE" \
    fetch -q --depth=1 "$REPO" "$REF"
  git -c core.hooksPath=/dev/null -C "$STAGE" checkout -q --detach FETCH_HEAD
  local commit release
  commit="$(git -C "$STAGE" rev-parse HEAD)"
  [[ "$commit" =~ ^[0-9a-f]{40}$ ]] || fail '无法确认 Git 提交。'
  [[ -z "$(find "$STAGE" -path "$STAGE/.git" -prune -o -type l -print -quit)" ]] \
    || fail '发布内容含符号链接，已停止。'
  rm -rf -- "$STAGE/.git"
  find "$STAGE" -type d -exec chmod 0755 {} +
  find "$STAGE" -type f -exec chmod 0644 {} +
  validate_release_files "$STAGE"
  if [[ "$BOT_UPDATE" == 1 ]]; then
    [[ -f "$STAGE/updater.py" ]] || fail '目标版本不支持机器人更新；旧服务尚未停止。'
    [[ "$commit" == "$REF" ]] || fail '获取的提交与固定目标不一致。'
  fi
  echo "采用提交：$commit"

  if [[ "$NEW_PROXY" == 1 ]]; then
    [[ -f "$STAGE/proxy_manager.py" && -f "$STAGE/proxy_node.py" ]] \
      || fail '所选版本不支持代理节点。'
    if systemctl is-active --quiet "$SERVICE" 2>/dev/null; then
      fail '检测到同名服务正在运行，请先检查已有安装，再通过菜单更换节点。'
    fi
    /usr/bin/python3 -E -s -B "$STAGE/proxy_manager.py" || fail '节点配置未完成，安装已停止。'
    load_managed_proxy
  fi

  CANDIDATE="$(mktemp "$CONFIG_DIR/.candidate-XXXXXXXX")"
  chown root:root "$CANDIDATE"; chmod 0600 "$CANDIDATE"
  local prepare=(prepare-config --output "$CANDIDATE" --home "$APP_HOME")
  if [[ -f "$CONFIG" ]]; then
    prepare+=(--old "$CONFIG")
  elif [[ -f "$APP/.env" ]]; then
    prepare+=(--old "$APP/.env")
  fi
  [[ "$RECONFIGURE" == 0 ]] || prepare+=(--reconfigure)
  [[ "$ENABLE_AUTO" == 0 ]] || prepare+=(--enable-auto)
  [[ -z "$HOST_ACCESS" ]] || prepare+=(--host-access "$HOST_ACCESS")
  [[ "$WRITE_PATHS_SET" == 0 ]] || prepare+=(--write-paths "$WRITE_PATHS")
  [[ -z "$AGY_PATH_OVERRIDE" ]] || prepare+=(--agy-path "$AGY_PATH_OVERRIDE")
  # This helper and its imports came from a new root-owned checkout, NOT an old venv.
  /usr/bin/python3 -E -s -B "$STAGE/manage.py" "${prepare[@]}"

  local fields=()
  mapfile -t fields < <(/usr/bin/python3 -E -s -B "$STAGE/manage.py" fields --config "$CANDIDATE")
  [[ "${#fields[@]}" == 4 && "${fields[0]}" == "$APP_HOME" ]] || fail '配置读取失败。'
  local work="${fields[1]}" state="${fields[2]}" agy="${fields[3]}"
  if [[ "$USE_EXISTING_AGY" == 1 ]]; then
    check_existing_agy "$agy"
    echo "正在检查已有的官方 agy：$agy"
    (cd -- "$APP_HOME" && as_user /usr/bin/timeout 15s "$agy" --version </dev/null) \
      || fail '已有 agy 无法启动，请检查架构、系统库或 CLI 版本。'
  fi
  user_dir "$work"
  user_dir "$state"
  echo '正在检查本地代码和 Telegram Bot……'
  local test_log
  test_log="$(mktemp "$RELEASES/.tests-XXXXXXXX")"
  if ! run_offline_tests "$STAGE" > "$test_log" 2>&1; then
    tail -n 80 "$test_log" >&2
    fail '离线自检失败，旧服务尚未被停止。'
  fi
  rm -f -- "$test_log"
  as_user /usr/bin/python3 -E -s -B "$STAGE/manage.py" check-token --config "$CANDIDATE"

  if [[ "$BOT_UPDATE" == 0 ]] && systemctl is-active --quiet "$SERVICE" 2>/dev/null; then
    if ! confirm_service_stop; then
      echo '已取消更新，旧服务保持运行。'
      rm -rf -- "$STAGE"
      STAGE=
      return 0
    fi
  fi
  BACKUP="$(mktemp -d "$BACKUPS/deploy-XXXXXXXX")"
  [[ ! -f "$CONFIG" ]] || cp -p -- "$CONFIG" "$BACKUP/config.env"
  [[ ! -f "$UNIT" ]] || cp -p -- "$UNIT" "$BACKUP/service"
  [[ ! -f "$CONFIG_DIR/current_commit" ]] || cp -p -- "$CONFIG_DIR/current_commit" "$BACKUP/current_commit"
  [[ ! -f "$AGY_MANAGED_MARKER" ]] || cp -p -- "$AGY_MANAGED_MARKER" "$BACKUP/managed-agy-path"
  OLD_ACTIVE=0
  OLD_ENABLED=0
  if systemctl is-active --quiet "$SERVICE" 2>/dev/null; then
    OLD_ACTIVE=1
  fi
  if [[ -f "$UNIT" ]] && systemctl is-enabled --quiet "$SERVICE" 2>/dev/null; then
    OLD_ENABLED=1
  fi
  TRANSACTION=1
  if [[ "$OLD_ACTIVE" == 1 ]]; then
    echo '正在停止旧服务；未完成任务不会自动重跑。'
    systemctl stop "$SERVICE" >/dev/null 2>&1 || true
    if systemctl is-active --quiet "$SERVICE" 2>/dev/null; then
      fail '旧服务没有停止，不能继续部署。'
    fi
  fi
  if pgrep -f '/opt/agy-telegram-remote/bot.py' >/dev/null 2>&1; then
    fail '检测到旧版本 bot.py 进程仍在运行，请先手动结束该进程。'
  fi

  local installed_now=0
  if [[ "$BOT_UPDATE" == 0 ]]; then
  if [[ "$USE_EXISTING_AGY" == 0 && ! -x "$agy" ]]; then
    [[ "$agy" == "$APP_HOME/.local/bin/agy" ]] || fail '自定义 AGY_PATH 不存在，请先人工安装。'
    echo '正在安装 Google 官方 agy……'
    local official_installer
    official_installer="$(mktemp "$RELEASES/.agy-installer-XXXXXXXX")"
    curl --proto '=https' --tlsv1.2 -fsSL https://antigravity.google/cli/install.sh \
      -o "$official_installer"
    chmod 0644 "$official_installer"
    if [[ ! -s "$official_installer" ]] || ! head -n 1 "$official_installer" | grep -q '^#!/bin/bash'; then
      rm -f -- "$official_installer"
      fail '官方 agy 安装器校验失败：下载内容为空或缺少合法的 bash 头部。'
    fi
    if ! grep -q 'DOWNLOAD_BASE_URL=' "$official_installer" || ! grep -q 'Antigravity CLI' "$official_installer"; then
      rm -f -- "$official_installer"
      fail '官方 agy 安装器校验失败：未包含官方受信任的结构特征。'
    fi
    local expected_hash="${AGY_INSTALLER_SHA256:-}"
    if [[ -n "$expected_hash" ]]; then
      local actual_hash
      actual_hash="$(sha256sum "$official_installer" | cut -d' ' -f1)"
      if [[ "$actual_hash" != "$expected_hash" ]]; then
        rm -f -- "$official_installer"
        fail "官方 agy 安装器哈希校验失败：实际哈希 $actual_hash 与预期 $expected_hash 不符。"
      fi
    fi
    as_user /bin/bash "$official_installer"
    rm -f -- "$official_installer"
    [[ -x "$agy" ]] || fail '官方安装器未在预期位置生成 agy。'
    installed_now=1
  fi

  echo
  echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
  echo ' 步骤 3/3：Google 账号授权'
  echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
  echo '已有有效登录会自动复用。需要登录时，请在 Google 官方终端界面完成授权。'

  local smoke_rc=10
  if [[ "$installed_now" == 0 && "$REAUTH" == 0 ]]; then
    if as_user /usr/bin/python3 -E -s -B "$STAGE/manage.py" smoke --config "$CANDIDATE" --allow-root; then
      smoke_rc=0
    else
      smoke_rc=$?
    fi
  fi
  if needs_auth "$smoke_rc" "$REAUTH" "$installed_now"; then
    as_user /usr/bin/python3 -E -s -B "$STAGE/manage.py" auth-login --config "$CANDIDATE" \
      || fail 'Google 账号授权未完成或失败。'
    if as_user /usr/bin/python3 -E -s -B "$STAGE/manage.py" smoke --config "$CANDIDATE" --allow-root; then
      smoke_rc=0
    else
      smoke_rc=$?
    fi
  fi
  [[ "$smoke_rc" == 0 ]] || fail \
    "agy 自检未通过（代码 $smoke_rc）。配额、网络和协议问题不能靠反复重新授权解决。"
  else
    [[ -x "$agy" ]] || fail '已有 agy 不存在；机器人更新不会安装或修改 Google CLI。'
  fi
  as_user /usr/bin/python3 -E -s -B "$STAGE/manage.py" check-local --config "$CANDIDATE"

  release="$RELEASES/$commit-$(date +%s)-$$"
  mv -- "$STAGE" "$release"
  STAGE=
  echo "$commit" > "$release/.commit"
  write_commit_record "$commit"
  SWITCHED=1
  if [[ -d "$APP" && ! -L "$APP" ]]; then
    LEGACY="$BACKUP/legacy-app"
    mv -- "$APP" "$LEGACY"
  fi
  ln -s -- "$release" "$APP.next.$$"
  mv -Tf -- "$APP.next.$$" "$APP"
  CONFIG_CHANGED=1
  mv -f -- "$CANDIDATE" "$CONFIG"
  CANDIDATE=
  chown root:root "$CONFIG"; chmod 0600 "$CONFIG"
  /usr/bin/python3 -E -s -B "$release/manage.py" unit --config "$CONFIG" --user root > "$BACKUP/new.service"
  UNIT_CHANGED=1
  install -o root -g root -m 0644 "$BACKUP/new.service" "$UNIT"
  install_update_unit "$release"
  systemctl daemon-reload
  systemctl enable "$SERVICE" >/dev/null 2>&1 || true
  systemctl reset-failed "$SERVICE" >/dev/null 2>&1 || true
  systemctl restart "$SERVICE"

  echo '正在验证机器人初始化和长轮询就绪……'
  local ready=0 pid
  for _ in {1..180}; do
    pid="$(systemctl show "$SERVICE" -p MainPID --value 2>/dev/null || true)"
    if systemctl is-active --quiet "$SERVICE" 2>/dev/null \
      && /usr/bin/python3 -E -s -B "$release/manage.py" check-ready \
        --file /run/agy-telegram-remote/ready.json --pid "${pid:-0}" 2>/dev/null; then
      ready=1
      break
    fi
    sleep 0.5
  done
  [[ "$ready" == 1 ]] || fail '服务没有通过应用级就绪检查；请查看 journalctl 日志。'
  if [[ "$USE_EXISTING_AGY" == 1 && -f "$AGY_MANAGED_MARKER" ]]; then
    AGY_MARKER_CHANGED=1
    rm -f -- "$AGY_MANAGED_MARKER"
  elif [[ "$installed_now" == 1 ]]; then
    AGY_MARKER_CHANGED=1
    printf '%s\n' "$agy" > "$AGY_MANAGED_MARKER"
    chown root:root "$AGY_MANAGED_MARKER"; chmod 0600 "$AGY_MANAGED_MARKER"
  fi
  COMMITTED=1
  echo '============================================='
  echo ' 🎉 安装成功！后台守护服务已启动就绪'
  echo '============================================='
  echo "• ⚙️ 配置文件：$CONFIG"
  echo "• 📁 核心工作目录：$work"
  echo "• 👤 运行系统账户：$APP_USER"
  echo "• 🔖 部署版本 Commit：$commit"
  echo "• 💾 升级回退备份：$BACKUP (root 私有，包含旧配置，请勿上传)"
  echo "• 📋 查看服务状态：sudo systemctl status $SERVICE --no-pager"
  echo "• 📜 查看实时日志：sudo journalctl -u $SERVICE -f"
  echo '━━━━━━━━━━━━━━━━━━━━'
  echo '👉 部署完成！请打开 Telegram 向你的机器人私聊发送 /start 开始体验。'
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi

