#!/usr/bin/env python3
"""Installer helpers. No shell-evaluated configuration, no third-party packages."""
from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import subprocess
import sys
import time
import warnings
from dataclasses import replace
from pathlib import Path
from typing import Mapping

from agy_runner import Runner, SMOKE_PROMPT, child_environment
from settings import (ConfigError, KEYS, TOKEN_RE, Settings, check_no_symlink, merged_config,
                      parse_allowed_ids, parse_env, read_private_text, serialize_env)
from state_store import read_json
from telegram_api import TelegramAPI, TelegramError


def service_unit(home: Path, workspace: Path, state: Path, user: str | None = None,
                 write_paths: tuple[Path, ...] = (), host_access: str = "restricted") -> str:
    # Paths have already passed Settings validation (no whitespace/%/newlines).
    run_user = "root"
    run_group = "root"
    protect_home = "no"
    writable = " ".join(str(path) for path in dict.fromkeys((home, workspace, state, *write_paths)))
    if host_access not in {"restricted", "full"}:
        raise ConfigError("未知主机权限模式。")
    isolation = ("NoNewPrivileges=no\nPrivateTmp=no\nProtectSystem=no\n"
                 "ProtectHome=no\nRestrictSUIDSGID=no\n" if host_access == "full" else
                 f"NoNewPrivileges=yes\nPrivateTmp=yes\nProtectSystem=strict\n"
                 f"ProtectHome={protect_home}\nReadWritePaths={writable}\n"
                 "CapabilityBoundingSet=\nAmbientCapabilities=\nRestrictSUIDSGID=yes\n")
    return f"""[Unit]
Description=Antigravity Telegram Remote
Wants=network-online.target
After=network-online.target
StartLimitIntervalSec=120
StartLimitBurst=5

[Service]
Type=simple
User={run_user}
Group={run_group}
WorkingDirectory=/opt/agy-telegram-remote
Environment=HOME={home}
Environment=PYTHONUNBUFFERED=1
ExecStart=/usr/bin/python3 -E -s -B /opt/agy-telegram-remote/bot.py --config /etc/agy-telegram-remote/config.env --ready-file /run/agy-telegram-remote/ready.json
Restart=on-failure
RestartSec=5
RestartPreventExitStatus=78
RuntimeDirectory=agy-telegram-remote
RuntimeDirectoryMode=0700
UMask=0077
{isolation.rstrip()}
KillMode=control-group
TimeoutStopSec=45

[Install]
WantedBy=multi-user.target
"""


def choose_token_hidden() -> bool:
    while True:
        choice = input("是否隐藏 Token 输入？[Y/n]：").strip().lower()
        if choice in ("", "y"):
            return True
        if choice == "n":
            return False
        print("请输入 y（隐藏）或 n（显示），直接回车默认隐藏。")


def prepare_config(args: argparse.Namespace) -> int:
    old: dict[str, str] = {}
    if args.old:
        old = parse_env(read_private_text(args.old))
        unknown = set(old) - KEYS
        if unknown:
            raise ConfigError("旧配置包含不支持的项目，请先备份并人工核对：" + ", ".join(sorted(unknown)))
    reconfigure = getattr(args, "reconfigure", False)
    token = ids = ""
    print("\n步骤 1/3：Telegram Bot Token")
    if reconfigure or not (old.get("TELEGRAM_BOT_TOKEN") or old.get("BOT_TOKEN")):
        hidden = choose_token_hidden()
        print("请输入 Telegram Bot Token（输入隐藏）：" if hidden else
              "请输入 Telegram Bot Token（输入会显示在屏幕上）：")
        if old.get("TELEGRAM_BOT_TOKEN") or old.get("BOT_TOKEN"):
            print("（已有 Token，直接回车保留。）")
        while True:
            if hidden:
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("error", getpass.GetPassWarning)
                        token = getpass.getpass("Token> ", stream=sys.stdout).strip()
                except getpass.GetPassWarning:
                    raise ConfigError("无法安全隐藏 Token 输入，请使用交互式终端重试。") from None
            else:
                token = input("Token> ").strip()
            if TOKEN_RE.fullmatch(token or old.get("TELEGRAM_BOT_TOKEN") or old.get("BOT_TOKEN", "")):
                break
            print("Token 格式不正确，请从 BotFather 完整复制后重试。")
    else:
        print("自动保留已有 Telegram Bot Token。")
    print("\n步骤 2/3：Telegram 数字 ID")
    if reconfigure or not old.get("ALLOWED_USER_IDS"):
        print("请输入 Telegram 数字 ID（多个 ID 用逗号分隔）：")
        if old.get("ALLOWED_USER_IDS"):
            print("直接回车保留已有白名单。")
        while True:
            ids = input("> ").strip()
            try:
                parse_allowed_ids(ids or old.get("ALLOWED_USER_IDS", ""))
                break
            except ConfigError as error:
                print(f"{error} 请检查后重新输入。")
    else:
        print("自动保留已有白名单。")
    home = getattr(args, "home", "/root") or "/root"
    values = merged_config(old, token, ids, home, args.enable_auto)
    if getattr(args, "agy_path", None) is not None:
        values["AGY_PATH"] = args.agy_path
    if getattr(args, "host_access", None) is not None:
        values["AGY_HOST_ACCESS"] = args.host_access
    if getattr(args, "write_paths", None) is not None:
        values["AGY_WRITE_PATHS"] = args.write_paths
    settings = Settings.from_mapping(values)
    check_write_paths(settings)
    for path in (settings.workspace, settings.home, settings.state_dir):
        check_no_symlink(path)
    # Destination is a root-created, group-readable candidate file.
    fd = os.open(args.output, os.O_WRONLY | os.O_TRUNC | os.O_NOFOLLOW)
    try:
        with os.fdopen(fd, "w", closefd=False, encoding="utf-8") as output:
            output.write(serialize_env(values))
            output.flush()
            os.fsync(output.fileno())
    finally:
        os.close(fd)
    print("\n已采用自动审批。" if settings.skip_permissions else "\n已保留原安装的非自动审批设置。")
    return 0


def check_write_paths(settings: Settings) -> None:
    if settings.host_access == "full":
        return
    for path in settings.write_paths:
        check_no_symlink(path)
        if not path.is_dir():
            raise ConfigError("AGY_WRITE_PATHS 中的目录必须预先存在，不能是文件或符号链接。")


async def smoke(settings: Settings, allow_root: bool = True) -> int:
    result = await Runner(replace(settings, timeout=90)).run(SMOKE_PROMPT, asyncio.Event())
    if result.outcome == "success" and result.text.strip() == "AGY ready.":
        print("AGY_SMOKE_OK")
        return 0
    print(f"AGY_SMOKE_FAILED outcome={result.outcome} category={result.category or 'unknown'}")
    if result.detail:
        print(result.detail)
    if result.text and result.text.strip() != "AGY ready.":
        print(result.text.strip())
    advice = {
        "auth": "请检查 Google 授权，必要时重新授权。",
        "quota": "可能是额度或限流问题，请检查额度并稍后重试。",
        "network": "可能是网络问题，请检查服务器网络、DNS 和代理后重试。",
        "capacity": "模型容量可能暂时不足，请稍后重试。",
        "location": "账号或服务器出口所在地区可能不受支持，请检查地区设置。",
        "permission": "工具权限可能不足，请检查当前权限配置。",
    }.get(result.category, "请查看上方自检信息并检查模型、网络和服务日志。")
    print("建议：" + advice)
    if result.category == "auth":
        return 10
    return {"quota": 12, "network": 13, "permission": 14}.get(result.category, 15)


async def check_token(settings: Settings) -> int:
    api = TelegramAPI(settings.token)
    try:
        me = await api.call("getMe")
        if not isinstance(me, dict) or me.get("is_bot") is not True:
            raise TelegramError()
        webhook = await api.call("getWebhookInfo")
        if not isinstance(webhook, dict):
            raise TelegramError()
        if webhook.get("url"):
            print("此 Bot 已配置 webhook。请先人工移除或换专用 Bot；安装器不会擅自删除它。")
            return 16
    except TelegramError as error:
        print(f"Telegram 检查失败，代码 {error.code or '网络/协议'}；未输出 Token。")
        if error.code in (401, 404):
            print("建议：检查 Bot Token 是否完整、有效；如需修改，使用 --reconfigure。")
        elif error.code == 429:
            print("建议：Telegram 暂时限流，请稍后重试。")
        else:
            print("建议：检查服务器到 Telegram 的网络、代理和服务状态，稍后重试。")
        return 17
    print("TELEGRAM_CHECK_OK")
    return 0


def oauth_environment(home: Path, inherited: Mapping[str, str] | None = None) -> dict[str, str]:
    """Keep proxy and SSH settings while leaving credentials with agy."""
    inherited = os.environ if inherited is None else inherited
    env = child_environment(home, inherited)
    env.pop("NO_COLOR", None)
    env["TERM"] = inherited.get("TERM", "xterm-256color")
    env["LANG"] = inherited.get("LANG", "C.UTF-8")
    for key in ("LC_ALL", "LC_CTYPE", "TMPDIR", "TZ", "SSH_CLIENT", "SSH_CONNECTION", "SSH_TTY"):
        if key in inherited:
            env[key] = inherited[key]
    return env


def auth_login(agy: Path, home: Path, workspace: Path) -> int:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ConfigError("请在交互式 SSH 终端完成 Google 授权。")
    if not agy.is_file() or not os.access(agy, os.X_OK):
        raise ConfigError("agy 不存在或不可执行。")

    env = oauth_environment(home)
    command = [str(agy)]
    try:
        acp_help = subprocess.run(
            [*command, "acp", "--help"], cwd=workspace, env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=10, check=False,
        )
    except subprocess.TimeoutExpired:
        pass
    else:
        if acp_help.returncode == 0 and b"--login" in acp_help.stdout:
            command.extend(("acp", "--login"))

    print("请在官方 agy 终端完成 Google 登录。若进入聊天界面，请在确认登录后输入 /exit 返回安装向导。",
          flush=True)
    return subprocess.run(command, cwd=workspace, env=env, check=False).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare-config")
    prepare.add_argument("--old", type=Path)
    prepare.add_argument("--output", type=Path, required=True)
    prepare.add_argument("--home", default="/root", nargs="?")
    prepare.add_argument("--reconfigure", action="store_true")
    prepare.add_argument("--enable-auto", action="store_true")
    prepare.add_argument("--write-paths", default=None)
    prepare.add_argument("--agy-path", default=None)
    prepare.add_argument("--host-access", choices=("restricted", "full"), default=None)
    for command in ("fields", "smoke", "check-token", "unit", "check-local"):
        child = sub.add_parser(command)
        child.add_argument("--config", type=Path, required=True)
        if command == "unit":
            child.add_argument("--user", type=str, default=None)
        elif command == "smoke":
            child.add_argument("--allow-root", action="store_true")
    auth_cmd = sub.add_parser("auth-login")
    auth_cmd.add_argument("--config", type=Path, default=None)
    auth_cmd.add_argument("--agy", type=Path, default=None)
    auth_cmd.add_argument("--home", type=Path, default=None)
    auth_cmd.add_argument("--workspace", type=Path, default=None)
    ready = sub.add_parser("check-ready")
    ready.add_argument("--file", type=Path, required=True)
    ready.add_argument("--pid", type=int, required=True)
    health = sub.add_parser("check-health")
    health.add_argument("--file", type=Path, required=True)
    health.add_argument("--pid", type=int, required=True)
    health.add_argument("--max-poll-age", type=float, default=90.0)
    args = parser.parse_args()
    try:
        if args.command == "prepare-config":
            return prepare_config(args)
        if args.command in {"check-ready", "check-health"}:
            data = read_json(args.file, 1024)
            is_health = args.command == "check-health"
            stamp = data.get("last_poll_at" if is_health else "started_at") if isinstance(data, dict) else None
            valid = (
                args.pid > 0 and (not is_health or args.max_poll_age >= 30)
                and isinstance(data, dict) and data.get("pid") == args.pid
                and data.get("initialized") is True and data.get("polling_ready") is True
                and type(stamp) in {int, float}
                and 0 <= time.time() - stamp <= (args.max_poll_age if is_health else 120)
                and (is_health or time.time() - stamp < 120)
            )
            return 0 if valid else 1
        if args.command == "auth-login":
            if args.config:
                settings = Settings.load(args.config)
                agy_path = settings.agy
                home_path = settings.home
                work_path = settings.workspace
            else:
                home_path = args.home or Path(os.environ.get("HOME", "/root"))
                agy_path = args.agy or (home_path / ".local" / "bin" / "agy")
                work_path = args.workspace or home_path
            return auth_login(agy_path, home_path, work_path)
        settings = Settings.load(args.config)
        if args.command == "fields":
            print(settings.home)
            print(settings.workspace)
            print(settings.state_dir)
            print(settings.agy)
        elif args.command == "smoke":
            return asyncio.run(smoke(settings, allow_root=getattr(args, "allow_root", False)))
        elif args.command == "check-token":
            return asyncio.run(check_token(settings))
        elif args.command == "unit":
            check_write_paths(settings)
            print(service_unit(settings.home, settings.workspace, settings.state_dir,
                               user=getattr(args, "user", None), write_paths=settings.write_paths,
                               host_access=settings.host_access), end="")
        elif args.command == "check-local":
            check_write_paths(settings)
            for path in (settings.home, settings.workspace, settings.state_dir):
                check_no_symlink(path)
                if not path.is_dir() or not os.access(path, os.R_OK | os.W_OK | os.X_OK):
                    raise ConfigError("运行目录不存在或权限不正确。")
            if not settings.agy.is_file() or not os.access(settings.agy, os.X_OK):
                raise ConfigError("agy 不存在或不可执行。")
            print("LOCAL_CHECK_OK")
        return 0
    except (EOFError, KeyboardInterrupt):
        print("\n输入已取消。", file=sys.stderr)
        return 20
    except (ConfigError, OSError, ValueError) as error:
        # Only our own ConfigError strings are guaranteed not to contain secrets.
        text = str(error) if isinstance(error, ConfigError) else "本地配置或文件检查失败。"
        print(text, file=sys.stderr)
        return 21


if __name__ == "__main__":
    sys.exit(main())
