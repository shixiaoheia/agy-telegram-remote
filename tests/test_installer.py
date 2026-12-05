import asyncio
import contextlib
import io
import os
import pty
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
try:
    from .common import ROOT, config_values, settings_at
except ImportError:
    from common import ROOT, config_values, settings_at
from agy_runner import Result, SMOKE_PROMPT, build_command
from manage import auth_login, check_token, main, oauth_environment, service_unit, smoke
from settings import ConfigError, Settings, parse_env
from telegram_api import TelegramError

class InstallerTests(unittest.TestCase):
    def test_full_host_access_unit_and_config_round_trip(self):
        with tempfile.TemporaryDirectory() as temp:
            old, dest = Path(temp) / "old", Path(temp) / "candidate"
            old.write_text("\n".join(f"{k}={v}" for k, v in (config_values() | {
                "AGY_SKIP_PERMISSIONS": "false",
            }).items()))
            dest.touch()
            for flags, full in ((["--host-access", "full", "--enable-auto"], True),
                                ([], True), (["--host-access", "restricted"], False)):
                with patch("sys.argv", ["manage.py", "prepare-config", "--old", str(old),
                                        "--output", str(dest), *flags]), \
                     patch("builtins.input", return_value=""), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main(), 0)
                settings = Settings.load(dest)
                self.assertEqual(settings.host_access, "full" if full else "restricted")
                self.assertTrue(settings.skip_permissions)
                self.assertEqual(settings.token, config_values()["TELEGRAM_BOT_TOKEN"])
                output = io.StringIO()
                with patch("sys.argv", ["manage.py", "unit", "--config", str(dest)]), \
                     contextlib.redirect_stdout(output):
                    self.assertEqual(main(), 0)
                unit = output.getvalue()
                if full:
                    for directive in ("NoNewPrivileges=no", "PrivateTmp=no", "ProtectSystem=no",
                                      "ProtectHome=no", "RestrictSUIDSGID=no", "User=root"):
                        self.assertIn(directive + "\n", unit)
                    for directive in ("CapabilityBoundingSet=", "AmbientCapabilities=", "ReadWritePaths="):
                        self.assertNotIn(directive, unit)
                else:
                    self.assertIn("ProtectSystem=strict\n", unit)
                    self.assertIn("CapabilityBoundingSet=\n", unit)
                old.write_text(dest.read_text())

    def test_host_access_validation_and_default(self):
        self.assertEqual(Settings.from_mapping(config_values()).host_access, "restricted")
        with self.assertRaises(ConfigError):
            Settings.from_mapping(config_values() | {"AGY_HOST_ACCESS": "fulll"})
        with self.assertRaises(ConfigError):
            service_unit(Path("/root"), Path("/root"), Path("/var/lib/agy-telegram-remote"),
                         host_access="invalid")

    def test_help_does_not_install(self):
        result = subprocess.run(["bash", str(ROOT / "install.sh"), "--help"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("--uninstall", result.stdout)
        self.assertIn("--full-host-access", result.stdout)
        self.assertIn("--restricted-host-access", result.stdout)

    def test_purge_requires_explicit_uninstall(self):
        result = subprocess.run(["bash", str(ROOT / "install.sh"), "--purge"],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--uninstall", result.stderr)

    def test_uninstall_proxy_checks_follow_the_selected_unit_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            drop = base / "agy-telegram-remote.service.d"
            drop.mkdir()
            outside = base / "outside"
            outside.write_text("preserve")
            (drop / "90-agy-managed-proxy.conf").symlink_to(outside)
            script = r'''
source "$1"
BASE="$2"; UNIT="$BASE/service"; APP="$BASE/app"; CONFIG="$BASE/missing"; APP_HOME="$BASE/home"
systemctl() { echo invoked > "$BASE/invoked"; }
echo y | uninstall
'''
            result = subprocess.run(["bash", "-c", script, "_", str(ROOT / "install.sh"), str(base)],
                                    capture_output=True, text=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("代理相关路径是符号链接", result.stderr)
            self.assertEqual(outside.read_text(), "preserve")

    def test_offline_launcher_targets_nobody_with_an_empty_environment(self):
        script = r'''
source "$1"
runuser() { printf '%s\n' "$@"; }
run_offline_tests "$2"
'''
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(["bash", "-c", script, "_", str(ROOT / "install.sh"), temp],
                                    capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("-u\nnobody\n--\n/usr/bin/env\n-i\n", result.stdout)
        self.assertIn("/usr/bin/python3\n-I\n-B\n-m\nunittest", result.stdout)

    def test_offline_launcher_does_not_consume_installer_answers(self):
        script = r'''
source "$1"
runuser() {
  if IFS= read -r answer; then return 90; fi
  printf 'TEST_STDIN_EOF\n'
}
run_offline_tests "$2"
IFS= read -r answer
[[ "$answer" == installer-answer ]] || exit 91
printf 'INSTALLER_INPUT_PRESERVED\n'
'''
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(["bash", "-c", script, "_", str(ROOT / "install.sh"), temp],
                                    input="installer-answer\n", capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("TEST_STDIN_EOF", result.stdout)
        self.assertIn("INSTALLER_INPUT_PRESERVED", result.stdout)

    def test_offline_launcher_detaches_from_an_open_terminal_but_keeps_menu_interactive(self):
        script = r'''
source "$1"
runuser() {
  [[ ! -t 0 ]] || return 90
  if IFS= read -r answer; then return 91; fi
  printf 'TEST_STDIN_EOF\n'
}
[[ -t 0 ]] || exit 92
run_offline_tests "$2"
[[ -t 0 ]] || exit 93
printf 'MENU_TERMINAL_PRESERVED\n'
'''
        master, slave = pty.openpty()
        try:
            with tempfile.TemporaryDirectory() as temp:
                result = subprocess.run(["bash", "-c", script, "_", str(ROOT / "install.sh"), temp],
                                        stdin=slave, capture_output=True, text=True, timeout=5)
        finally:
            os.close(slave)
            os.close(master)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("TEST_STDIN_EOF", result.stdout)
        self.assertIn("MENU_TERMINAL_PRESERVED", result.stdout)

    def test_purge_removes_all_project_components_but_not_workspace(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            code = r'''
source "$1"
BASE="$2"
APP="$BASE/app"; RELEASES="$BASE/releases"; CONFIG_DIR="$BASE/config"; CONFIG="$CONFIG_DIR/config.env"
STATE_BASE="$BASE/state"; BACKUPS="$BASE/backups"; UNIT="$BASE/service"; RUNTIME_DIR="$BASE/runtime"
APP_HOME="$BASE/home"; INPUT_DIR="$APP_HOME/.agy-telegram-inputs"; AGY_MANAGED_MARKER="$CONFIG_DIR/managed-agy-path"
DEPLOY_LOCK_FILE="$BASE/deploy.lock"; SERVICE=test-service; PURGE=1
mkdir -p "$RELEASES/current" "$CONFIG_DIR" "$STATE_BASE" "$BACKUPS" "$RUNTIME_DIR" "$INPUT_DIR" "$APP_HOME/.local/bin" "$APP_HOME/.gemini/antigravity-cli"
ln -s "$RELEASES/current" "$APP"
touch "$CONFIG" "$STATE_BASE/state" "$BACKUPS/backup" "$RUNTIME_DIR/ready.json" "$INPUT_DIR/file" "$DEPLOY_LOCK_FILE"
touch "$APP_HOME/.local/bin/agy" "$APP_HOME/.gemini/antigravity-cli/token" "$APP_HOME/workspace-file"
echo "$APP_HOME/.local/bin/agy" > "$AGY_MANAGED_MARKER"
systemctl() { [[ "$1" == is-active ]] && return 3; return 0; }
echo y | uninstall
for path in "$APP" "$RELEASES" "$CONFIG_DIR" "$STATE_BASE" "$BACKUPS" "$UNIT" "$RUNTIME_DIR" "$INPUT_DIR" "$APP_HOME/.local/bin/agy" "$APP_HOME/.gemini/antigravity-cli"; do
  [[ ! -e "$path" && ! -L "$path" ]] || exit 9
done
[[ -f "$APP_HOME/workspace-file" && -f "$DEPLOY_LOCK_FILE" ]]
'''
            result = subprocess.run(["bash", "-c", code, "_", str(ROOT / "install.sh"), str(base)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_uninstall_decline_and_eof_leave_service_untouched(self):
        script = r'''
source "$1"
UNIT="$2/service"; PURGE=1; APP_HOME="$2/home"; CONFIG="$2/missing"; APP="$2/app"
mkdir "$APP_HOME"
touch "$UNIT"
systemctl() { echo invoked > invoked; }
uninstall
[[ -f "$UNIT" && ! -e invoked ]]
'''
        for response in ("n\n", "invalid\nn\n", ""):
            with self.subTest(response=response), tempfile.TemporaryDirectory() as temp:
                result = subprocess.run(["bash", "-c", script, "_", str(ROOT / "install.sh"), temp],
                                        cwd=temp, input=response, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("已取消", result.stdout)

    def test_purge_rejects_symlink_before_stopping_service(self):
        script = r'''
source "$1"
BASE="$2"; UNIT="$BASE/service"; PURGE=1; APP_HOME="$BASE/home"; CONFIG="$BASE/missing"; APP="$BASE/app"
RELEASES="$BASE/releases"; CONFIG_DIR="$BASE/config"; AGY_MANAGED_MARKER="$CONFIG_DIR/marker"
STATE_BASE="$BASE/state"; BACKUPS="$BASE/backups"; RUNTIME_DIR="$BASE/runtime"; INPUT_DIR="$BASE/inputs"
mkdir "$BASE/outside" "$APP_HOME"
ln -s "$BASE/outside" "$STATE_BASE"
touch "$UNIT"
systemctl() { echo invoked > "$BASE/invoked"; }
echo y | uninstall
'''
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(["bash", "-c", script, "_", str(ROOT / "install.sh"), temp],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("符号链接", result.stderr)
            self.assertTrue((Path(temp) / "service").exists())
            self.assertFalse((Path(temp) / "invoked").exists())

    def test_purge_custom_workspace_and_preserve_other_files(self):
        script = r'''
source "$1"
BASE="$2"; APP_HOME="$BASE/home"; APP="$BASE/app"; RELEASES="$BASE/releases"
CONFIG_DIR="$BASE/config"; CONFIG="$CONFIG_DIR/config.env"; STATE_BASE="$BASE/state"
BACKUPS="$BASE/backups"; UNIT="$BASE/service"; RUNTIME_DIR="$BASE/runtime"
INPUT_DIR="$APP_HOME/.agy-telegram-inputs"; AGY_MANAGED_MARKER="$CONFIG_DIR/marker"; PURGE=1
mkdir -p "$CONFIG_DIR" "$INPUT_DIR" "$APP_HOME/project/.agy-telegram-inputs"
printf "AGY_WORKSPACE='%s'\n" "$APP_HOME/project" > "$CONFIG"
touch "$INPUT_DIR/default" "$APP_HOME/project/.agy-telegram-inputs/file" "$APP_HOME/project/keep"
systemctl() { [[ "$1" == is-active ]] && return 3; return 0; }
echo y | uninstall
[[ ! -e "$INPUT_DIR" && ! -e "$APP_HOME/project/.agy-telegram-inputs" && -f "$APP_HOME/project/keep" ]]
'''
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(["bash", "-c", script, "_", str(ROOT / "install.sh"), temp],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("project/.agy-telegram-inputs", result.stdout)

    def test_custom_workspace_symlink_is_rejected_without_side_effects(self):
        script = r'''
source "$1"
BASE="$2"; APP_HOME="$BASE/home"; APP="$BASE/app"; CONFIG="$BASE/config"; UNIT="$BASE/service"; PURGE=1
mkdir -p "$APP_HOME" "$BASE/outside"
ln -s "$BASE/outside" "$APP_HOME/project"
printf 'AGY_WORKSPACE=%s\n' "$APP_HOME/project" > "$CONFIG"
touch "$UNIT"
systemctl() { echo called > "$BASE/called"; }
echo y | uninstall
'''
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(["bash", "-c", script, "_", str(ROOT / "install.sh"), temp],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue((Path(temp) / "service").exists())
            self.assertFalse((Path(temp) / "called").exists())

    def test_auth_decision_only_auth_failure_or_explicit_cases(self):
        script = 'source "$1"; needs_auth "$2" "$3" "$4"'
        for rc, reauth, installed, expected in [(0, 0, 0, False), (10, 0, 0, True),
                                                (12, 0, 0, False), (13, 0, 0, False),
                                                (14, 0, 0, False), (15, 0, 0, False),
                                                (13, 1, 0, True), (13, 0, 1, True)]:
            with self.subTest(rc=rc, reauth=reauth, installed=installed):
                result = subprocess.run(["bash", "-c", script, "_", str(ROOT / "install.sh"),
                                         str(rc), str(reauth), str(installed)])
                self.assertEqual(result.returncode == 0, expected)

    def test_update_stop_confirmation_decline(self):
        script = r'''
source "$1"
systemctl() { echo 0; }
if confirm_service_stop; then exit 9; fi
'''
        result = subprocess.run(["bash", "-c", script, "_", str(ROOT / "install.sh")],
                                input="bad\nn\n", capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("无法确认", result.stdout)
        self.assertIn("不会自动重跑", result.stdout)

    def test_bash_syntax(self):
        subprocess.run(["bash", "-n", str(ROOT / "install.sh")], check=True)

    def test_supported_architecture_uses_a_64_bit_userland(self):
        for arch, bits, supported in (("x86_64", "64", True), ("aarch64", "64", True),
                                      ("x86_64", "32", False), ("armv7l", "32", False),
                                      ("riscv64", "64", False)):
            with self.subTest(arch=arch, bits=bits):
                result = subprocess.run([
                    "bash", "-c", 'source "$1"; supported_arch "$2" "$3"', "_",
                    str(ROOT / "install.sh"), arch, bits,
                ])
                self.assertEqual(result.returncode == 0, supported)

    def test_reuse_requires_a_real_root_controlled_executable(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            agy = base / "agy"
            agy.touch(mode=0o700)
            linked = base / "linked"
            linked.symlink_to(agy)
            source = r'''
source "$1"
stat() {
  if [[ "$2" == %u ]]; then
    [[ "$4" != "$third_party" ]] && echo 0 || echo 1000
  elif [[ "$4" == "$writable_parent" ]]; then
    echo 0775
  else
    echo 0755
  fi
}
third_party="$3"
writable_parent="$4"
check_existing_agy "$2"
'''
            for target, unowned, writable, expected in (
                (agy, "", "", ""),
                (base / "missing", "", "", "找不到"),
                (linked, "", "", "符号链接"),
                (agy, str(agy), "", "root 管理"),
                (agy, "", str(base), "仅 root 可写"),
            ):
                with self.subTest(target=target, unowned=unowned, writable=writable):
                    result = subprocess.run(["bash", "-c", source, "_", str(ROOT / "install.sh"),
                                             str(target), unowned, writable],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode == 0, not expected, result.stderr)
                    self.assertIn(expected, result.stderr)

    def test_supported_os_matrix(self):
        for name, version, supported in [
            ("debian", "12", True), ("debian", "13", True), ("debian", "11", False),
            ("ubuntu", "22.04", True), ("ubuntu", "24.04", True),
            ("ubuntu", "22.01", False), ("ubuntu", "20.04", False),
            ("alpine", "3.20", False), ("debian", "bad", False),
        ]:
            with self.subTest(name=name, version=version):
                result = subprocess.run(
                    ["bash", "-c", 'source "$1"; supported_os "$2" "$3"',
                     "_", str(ROOT / "install.sh"), name, version],
                    capture_output=True,
                )
                self.assertEqual(result.returncode == 0, supported)

    def test_service_hardening_and_runtime(self):
        unit = service_unit(Path("/root"), Path("/root"),
                            Path("/var/lib/agy-telegram-remote"))
        self.assertIn("User=root", unit)
        self.assertIn("Group=root", unit)
        self.assertIn("ProtectHome=no", unit)
        self.assertIn("/usr/bin/python3 -E -s -B", unit)
        self.assertIn("NoNewPrivileges=yes", unit)
        self.assertIn("KillMode=control-group", unit)
        self.assertIn("ProtectSystem=strict", unit)
        self.assertIn("RuntimeDirectoryMode=0700", unit)
        self.assertNotIn("/venv/", unit)
        self.assertNotIn("TELEGRAM_BOT_TOKEN", unit)

    def test_root_mode_service_unit(self):
        unit = service_unit(Path("/root"), Path("/root"),
                            Path("/var/lib/agy-telegram-remote"))
        self.assertIn("User=root", unit)
        self.assertIn("Group=root", unit)
        self.assertIn("ProtectHome=no", unit)

    def test_extra_write_paths_keep_service_hardening(self):
        unit = service_unit(Path("/root"), Path("/root"), Path("/var/lib/agy-telegram-remote"),
                            write_paths=(Path("/etc/nginx"), Path("/opt/my-app")))
        self.assertIn("ReadWritePaths=/root /var/lib/agy-telegram-remote /etc/nginx /opt/my-app\n", unit)
        for directive in ("ProtectSystem=strict", "NoNewPrivileges=yes", "CapabilityBoundingSet=",
                          "PrivateTmp=yes", "KillMode=control-group"):
            self.assertIn(directive + "\n", unit)

    def test_write_paths_cli_preserves_replaces_and_clears(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            first, second = base / "first", base / "second"
            first.mkdir()
            second.mkdir()
            old, dest = base / "old", base / "candidate"
            old.write_text("\n".join(f"{k}={v}" for k, v in (config_values() | {
                "AGY_WRITE_PATHS": str(first), "AGY_SKIP_PERMISSIONS": "false",
            }).items()))
            dest.touch()
            for flags, expected in (([], (first,)), (["--write-paths", str(second)], (second,)),
                                    (["--write-paths", ""], ())):
                argv = ["manage.py", "prepare-config", "--old", str(old), "--output", str(dest), *flags]
                with self.subTest(flags=flags), patch("sys.argv", argv), \
                     patch("builtins.input", return_value=""), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main(), 0)
                settings = Settings.load(dest)
                self.assertEqual(settings.write_paths, expected)
                self.assertFalse(settings.skip_permissions)
                self.assertEqual(settings.token, config_values()["TELEGRAM_BOT_TOKEN"])
                output = io.StringIO()
                with patch("sys.argv", ["manage.py", "unit", "--config", str(dest)]), \
                     contextlib.redirect_stdout(output):
                    self.assertEqual(main(), 0)
                writable = next(line for line in output.getvalue().splitlines() if line.startswith("ReadWritePaths="))
                self.assertEqual(writable, "ReadWritePaths=/root /var/lib/agy-telegram-remote"
                                 + "".join(f" {path}" for path in expected))

    def test_invalid_write_directory_does_not_overwrite_candidate(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            target = base / "target"
            target.mkdir()
            link = base / "link"
            link.symlink_to(target, target_is_directory=True)
            dest = base / "candidate"
            for path in (link, base / "missing", dest):
                dest.write_text("unchanged")
                argv = ["manage.py", "prepare-config", "--output", str(dest), "--write-paths", str(path)]
                with self.subTest(path=path), patch("sys.argv", argv), \
                     patch("manage.choose_token_hidden", return_value=True), \
                     patch("manage.getpass.getpass", return_value=config_values()["TELEGRAM_BOT_TOKEN"]), \
                     patch("builtins.input", return_value="12345"), \
                     contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(main(), 21)
                self.assertEqual(dest.read_text(), "unchanged")

    def test_write_paths_flag_requires_value(self):
        result = subprocess.run(["bash", str(ROOT / "install.sh"), "--write-paths"],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--write-paths 缺少值", result.stderr)

    def test_no_old_venv_or_dotenv_execution(self):
        script = (ROOT / "install.sh").read_text()
        self.assertNotIn("/venv/bin/python", script)
        self.assertNotIn('source "$CONFIG"', script)
        self.assertNotIn('. "$CONFIG"', script)
        self.assertIn('as_user /usr/bin/python3', script)
        self.assertIn("check-ready", script)
        self.assertIn('CONFIG_CHANGED=1', script)
        self.assertIn("rollback", script)

    def test_only_three_numbered_wizard_steps(self):
        text = (ROOT / "install.sh").read_text() + (ROOT / "manage.py").read_text()
        for number in range(1, 4):
            self.assertEqual(text.count(f"步骤 {number}/3"), 1)
        self.assertNotIn("步骤 4/", text)
        self.assertNotIn("PERMISSION_CONFIRM", text)
        self.assertNotIn("AUTH_START", text)

    def test_prepare_config_prompts_only_two_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "candidate"
            dest.touch()
            argv = ["manage.py", "prepare-config", "--output", str(dest),
                    "--home", "/root"]
            with patch("sys.argv", argv), \
                 patch("manage.choose_token_hidden", return_value=True), \
                 patch("manage.getpass.getpass", return_value=config_values()["TELEGRAM_BOT_TOKEN"]) as secret, \
                 patch("builtins.input", return_value="12345") as inp, \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
            self.assertEqual(secret.call_count, 1)
            self.assertEqual(inp.call_count, 1)
            self.assertTrue(Settings.load(dest).skip_permissions)

    def test_prepare_config_preserves_old_settings(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            old, dest = base / "old", base / "candidate"
            work_dir = base / "project"
            work_dir.mkdir()
            old.write_text("\n".join(f"{k}={v}" for k, v in (config_values() | {
                "AGY_WORKSPACE": str(work_dir),
                "AGY_HOME": str(base),
                "AGY_SKIP_PERMISSIONS": "false", "AGY_TIMEOUT_SECONDS": "321",
            }).items()))
            dest.touch()
            argv = ["manage.py", "prepare-config", "--old", str(old),
                    "--output", str(dest), "--home", str(base)]
            with patch("sys.argv", argv), \
                 patch("builtins.input", side_effect=AssertionError("upgrade must not prompt")), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
            value = Settings.load(dest)
            self.assertFalse(value.skip_permissions)
            self.assertEqual(value.timeout, 321)
            self.assertEqual(value.workspace, work_dir)

    def test_prepare_config_updates_only_the_selected_agy_path(self):
        with tempfile.TemporaryDirectory() as td:
            old, dest = Path(td) / "old", Path(td) / "candidate"
            existing = config_values() | {
                "AGY_PATH": "/root/.local/bin/agy",
                "AGY_MODEL": "gemini-2.5-pro",
                "AGY_SKIP_PERMISSIONS": "false",
            }
            old.write_text("\n".join(f"{key}={value}" for key, value in existing.items()))
            dest.touch()
            args = ["manage.py", "prepare-config", "--old", str(old), "--output", str(dest),
                    "--agy-path", "/opt/google/agy"]
            with patch("sys.argv", args), patch("builtins.input") as prompt, \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
                prompt.assert_not_called()
            saved = parse_env(dest.read_text())
            self.assertEqual({key: saved[key] for key in existing},
                             existing | {"AGY_PATH": "/opt/google/agy"})

    def test_reconfigure_explicitly_prompts_and_changes_only_requested_values(self):
        with tempfile.TemporaryDirectory() as temp:
            old, dest = Path(temp) / "old", Path(temp) / "candidate"
            old.write_text("\n".join(f"{k}={v}" for k, v in (config_values() | {
                "AGY_HOST_ACCESS": "full", "AGY_SKIP_PERMISSIONS": "false",
            }).items()))
            dest.touch()
            argv = ["manage.py", "prepare-config", "--old", str(old),
                    "--output", str(dest), "--reconfigure"]
            with patch("sys.argv", argv), patch("manage.choose_token_hidden", return_value=True), \
                    patch("manage.getpass.getpass", return_value="") as secret, \
                    patch("builtins.input", return_value="67890") as prompt, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
            self.assertEqual(secret.call_count, 1)
            self.assertEqual(prompt.call_count, 1)
            value = Settings.load(dest)
            self.assertEqual(value.allowed, frozenset({67890}))
            self.assertEqual(value.token, config_values()["TELEGRAM_BOT_TOKEN"])
            self.assertEqual(value.host_access, "full")
            self.assertFalse(value.skip_permissions)

    def test_update_prompts_only_for_missing_ids(self):
        with tempfile.TemporaryDirectory() as temp:
            old, dest = Path(temp) / "old", Path(temp) / "candidate"
            old.write_text("\n".join(f"{k}={v}" for k, v in config_values().items() if k != "ALLOWED_USER_IDS"))
            dest.touch()
            argv = ["manage.py", "prepare-config", "--old", str(old), "--output", str(dest)]
            with patch("sys.argv", argv), patch("builtins.input", return_value="12345") as prompt, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
            self.assertEqual(prompt.call_count, 1)
            self.assertEqual(Settings.load(dest).token, config_values()["TELEGRAM_BOT_TOKEN"])

    def test_invalid_token_and_id_retry_without_revealing_token(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "candidate"
            dest.touch()
            argv = ["manage.py", "prepare-config", "--output", str(dest)]
            output = io.StringIO()
            with patch("sys.argv", argv), \
                    patch("manage.choose_token_hidden", return_value=True), \
                    patch("manage.getpass.getpass", side_effect=["bad", config_values()["TELEGRAM_BOT_TOKEN"]]) as secret, \
                    patch("builtins.input", side_effect=["invalid", "0", "12345"]) as ids, \
                    contextlib.redirect_stdout(output):
                self.assertEqual(main(), 0)
            self.assertEqual(secret.call_count, 2)
            self.assertEqual(ids.call_count, 3)
            self.assertNotIn(config_values()["TELEGRAM_BOT_TOKEN"], output.getvalue())
            self.assertIn("Token 格式不正确", output.getvalue())
            self.assertIn("数字 ID 超出范围", output.getvalue())
            self.assertEqual(Settings.load(dest).allowed, frozenset({12345}))

    def test_no_echo_fallback_aborts_without_writing_candidate(self):
        import getpass
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "candidate"
            dest.write_text("unchanged")
            argv = ["manage.py", "prepare-config", "--output", str(dest)]
            errors = io.StringIO()
            with patch("sys.argv", argv), patch("manage.choose_token_hidden", return_value=True), \
                    patch("manage.getpass.getpass", side_effect=getpass.GetPassWarning), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                self.assertEqual(main(), 21)
            self.assertEqual(dest.read_text(), "unchanged")
            self.assertIn("无法安全隐藏", errors.getvalue())

    def test_visible_token_choice_retries_and_does_not_use_getpass(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "candidate"
            dest.touch()
            argv = ["manage.py", "prepare-config", "--output", str(dest)]
            output = io.StringIO()
            with patch("sys.argv", argv), \
                    patch("builtins.input", side_effect=["wrong", "n", "invalid", config_values()["TELEGRAM_BOT_TOKEN"], "12345"]), \
                    patch("manage.getpass.getpass", side_effect=AssertionError("visible input must not use getpass")), \
                    contextlib.redirect_stdout(output):
                self.assertEqual(main(), 0)
            self.assertIn("请输入 y", output.getvalue())
            self.assertIn("输入会显示在屏幕上", output.getvalue())
            self.assertIn("Token 格式不正确", output.getvalue())
            self.assertEqual(Settings.load(dest).token, config_values()["TELEGRAM_BOT_TOKEN"])

    def test_visibility_default_and_case_insensitive_choice(self):
        from manage import choose_token_hidden
        for choice, expected in (("", True), ("Y", True), ("y", True), ("N", False), ("n", False)):
            with self.subTest(choice=choice), patch("builtins.input", return_value=choice):
                self.assertEqual(choose_token_hidden(), expected)

    def test_visibility_choice_eof_cancels_without_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "candidate"
            dest.write_text("unchanged")
            argv = ["manage.py", "prepare-config", "--output", str(dest)]
            with patch("sys.argv", argv), patch("builtins.input", side_effect=EOFError), \
                    patch("manage.getpass.getpass", side_effect=AssertionError("should not read token")), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(), 20)
            self.assertEqual(dest.read_text(), "unchanged")

    def test_reconfigure_visible_blank_preserves_old_token(self):
        with tempfile.TemporaryDirectory() as temp:
            old, dest = Path(temp) / "old", Path(temp) / "candidate"
            old.write_text("\n".join(f"{k}={v}" for k, v in config_values().items()))
            dest.touch()
            argv = ["manage.py", "prepare-config", "--old", str(old), "--output", str(dest), "--reconfigure"]
            with patch("sys.argv", argv), patch("builtins.input", side_effect=["n", "", ""]), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
            self.assertEqual(Settings.load(dest).token, config_values()["TELEGRAM_BOT_TOKEN"])

    def test_service_status_reports_only_observed_state(self):
        script = r'''
source "$1"
systemctl() { [[ "$2" != bad ]] || return 1; echo "$2"; }
SERVICE="$2"
report_service_state
'''
        for state, expected in (("active", "运行中"), ("failed", "启动失败"),
                                ("inactive", "未运行"), ("bad", "无法确认")):
            with self.subTest(state=state):
                result = subprocess.run(["bash", "-c", script, "_", str(ROOT / "install.sh"), state],
                                        capture_output=True, text=True)
                self.assertIn(expected, result.stderr)

    def test_rollback_restores_files_in_temporary_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            (base / "old").mkdir()
            (base / "new").mkdir()
            (base / "backup").mkdir()
            (base / "app").symlink_to(base / "new")
            (base / "config").write_text("new config")
            (base / "unit").write_text("new unit")
            (base / "backup/config.env").write_text("old config")
            (base / "backup/service").write_text("old unit")
            (base / "backup/managed-agy-path").write_text("/root/.local/bin/agy\n")
            code = r'''
source "$1"
APP="$2/app"; CONFIG="$2/config"; UNIT="$2/unit"; BACKUP="$2/backup"
OLD_TARGET="$2/old"; LEGACY=""
SWITCHED=1; CONFIG_CHANGED=1; UNIT_CHANGED=1; OLD_ACTIVE=1; OLD_ENABLED=1
AGY_MARKER_CHANGED=1; AGY_MANAGED_MARKER="$2/managed-agy-path"
systemctl() { return 0; }
rollback
'''
            subprocess.run(["bash", "-c", code, "_", str(ROOT / "install.sh"), str(base)],
                           check=True, capture_output=True)
            self.assertEqual((base / "app").resolve(), base / "old")
            self.assertEqual((base / "config").read_text(), "old config")
            self.assertEqual((base / "unit").read_text(), "old unit")
            self.assertEqual((base / "managed-agy-path").read_text(), "/root/.local/bin/agy\n")

    def test_commit_record_and_rollback_preserve_previous_or_missing_version(self):
        for has_previous in (True, False):
            with self.subTest(previous=has_previous), tempfile.TemporaryDirectory() as temp:
                base = Path(temp)
                (base / "etc").mkdir()
                (base / "backup").mkdir()
                marker = base / "etc/current_commit"
                if has_previous:
                    marker.write_text("a" * 40 + "\n")
                    (base / "backup/current_commit").write_text("a" * 40 + "\n")
                code = r'''
source "$1"
CONFIG_DIR="$2/etc"; APP="$2/app"; CONFIG="$2/config"; UNIT="$2/unit"; BACKUP="$2/backup"
systemctl() { return 0; }
write_commit_record bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
[[ "$COMMIT_CHANGED" == 1 && $(cat "$CONFIG_DIR/current_commit") == bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb ]]
[[ $(stat -c %a "$CONFIG_DIR/current_commit") == 600 ]]
rollback
'''
                subprocess.run(["bash", "-c", code, "_", str(ROOT / "install.sh"), str(base)],
                               check=True, capture_output=True)
                if has_previous:
                    self.assertEqual(marker.read_text(), "a" * 40 + "\n")
                else:
                    self.assertFalse(marker.exists())
                self.assertEqual(list((base / "etc").glob(".current-commit-*")), [])

    def test_commit_record_replace_failure_is_not_ignored(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            marker = base / "current_commit"
            marker.write_text("a" * 40 + "\n")
            code = r'''
source "$1"
CONFIG_DIR="$2"
mv() { return 9; }
if write_commit_record bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb; then exit 7; fi
'''
            subprocess.run(["bash", "-c", code, "_", str(ROOT / "install.sh"), str(base)],
                           check=True, capture_output=True)
            self.assertEqual(marker.read_text(), "a" * 40 + "\n")
            self.assertEqual(list(base.glob(".current-commit-*")), [])

    def test_commit_record_refuses_link_without_changing_target(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            target = base / "target"
            target.write_text("do not change")
            (base / "current_commit").symlink_to(target)
            code = 'source "$1"; CONFIG_DIR="$2"; write_commit_record bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'
            result = subprocess.run(["bash", "-c", code, "_", str(ROOT / "install.sh"), str(base)],
                                    capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(target.read_text(), "do not change")

    def test_rollback_restores_legacy_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            (base / "new").mkdir()
            (base / "legacy").mkdir()
            (base / "legacy/file").write_text("old code")
            (base / "app").symlink_to(base / "new")
            (base / "backup").mkdir()
            code = r'''
source "$1"
APP="$2/app"; CONFIG="$2/config"; UNIT="$2/unit"; BACKUP="$2/backup"
OLD_TARGET=""; LEGACY="$2/legacy"
SWITCHED=1; CONFIG_CHANGED=1; UNIT_CHANGED=1; OLD_ACTIVE=0; OLD_ENABLED=0
systemctl() { return 0; }
rollback
'''
            subprocess.run(["bash", "-c", code, "_", str(ROOT / "install.sh"), str(base)],
                           check=True, capture_output=True)
            self.assertFalse((base / "app").is_symlink())
            self.assertEqual((base / "app/file").read_text(), "old code")

    def test_root_mode_defaults_in_installer(self):
        script = (ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn("APP_USER='root'", script)
        self.assertIn("APP_HOME=/root", script)
        self.assertNotIn("ensure_service_account", script)
        self.assertNotIn("userdel", script)

    def test_account_script_refuses_without_explicit_isolation(self):
        script = str(ROOT / "scripts/test_account_debian12.sh")
        base_env = {k: v for k, v in os.environ.items() if k != "AGY_TEST_ISOLATED_CONTAINER"}
        # Without flag and without env var
        r1 = subprocess.run(["bash", script], env=base_env, capture_output=True, text=True)
        self.assertEqual(r1.returncode, 2)
        self.assertIn("--confirm-isolated-environment", r1.stderr)

        # With flag but without env var
        r2 = subprocess.run(["bash", script, "--confirm-isolated-environment"],
                            env=base_env, capture_output=True, text=True)
        self.assertEqual(r2.returncode, 2)
        self.assertIn("AGY_TEST_ISOLATED_CONTAINER=1", r2.stderr)

        # With env var but without flag
        r3 = subprocess.run(["bash", script], env=base_env | {"AGY_TEST_ISOLATED_CONTAINER": "1"},
                            capture_output=True, text=True)
        self.assertEqual(r3.returncode, 2)
        self.assertIn("--confirm-isolated-environment", r3.stderr)

    def test_account_script_safety_and_scoped_cleanup(self):
        content = (ROOT / "scripts/test_account_debian12.sh").read_text(encoding="utf-8")
        self.assertIn("Test 1: Verify Debian 12 OS support check", content)
        self.assertIn("Test 2: Verify Root mode defaults", content)

    def test_deploy_lock_mutual_exclusion(self):
        with tempfile.TemporaryDirectory() as temp:
            lock_path = Path(temp) / "deploy.lock"
            code = r'''
stat() {
    if [[ "$1" == "-c" && "$2" == "%u" ]]; then
        echo "0"
        return 0
    fi
    command stat "$@"
}
source "$1"
DEPLOY_LOCK_FILE="$2"
exec 8>>"$DEPLOY_LOCK_FILE"
flock -n 8
acquire_deploy_lock
'''
            result = subprocess.run(["bash", "-c", code, "_", str(ROOT / "install.sh"), str(lock_path)],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("已有安装、更新或卸载进程正在运行", result.stderr)

    def test_deploy_lock_rejects_non_root_dir_when_root(self):
        with tempfile.TemporaryDirectory() as temp:
            lock_path = Path(temp) / "deploy.lock"
            code = r'''
stat() {
    if [[ "$1" == "-c" && "$2" == "%u" ]]; then
        echo "1001"
        return 0
    fi
    command stat "$@"
}
source "$1"
DEPLOY_LOCK_FILE="$2"
acquire_deploy_lock
'''
            result = subprocess.run(["bash", "-c", code, "_", str(ROOT / "install.sh"), str(lock_path)],
                                    capture_output=True, text=True)
            if os.geteuid() == 0:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("锁定目录不受 root 管理", result.stderr)

    def test_help_does_not_acquire_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            lock_path = Path(temp) / "deploy.lock"
            code = r'''
DEPLOY_LOCK_FILE="$2"
exec 8>>"$DEPLOY_LOCK_FILE"
flock -n 8
bash "$1" --help
'''
            result = subprocess.run(["bash", "-c", code, "_", str(ROOT / "install.sh"), str(lock_path)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            self.assertIn("用法：", result.stdout)

class SmokeTests(unittest.IsolatedAsyncioTestCase):
    async def test_telegram_failure_has_specific_safe_next_steps(self):
        with tempfile.TemporaryDirectory() as temp:
            config = settings_at(Path(temp))
            for code, expected in ((401, "Bot Token"), (429, "限流"), (0, "网络")):
                class FakeAPI:
                    def __init__(self, token):
                        pass
                    async def call(self, method):
                        raise TelegramError(code)
                out = io.StringIO()
                with self.subTest(code=code), patch("manage.TelegramAPI", FakeAPI), \
                        contextlib.redirect_stdout(out):
                    self.assertEqual(await check_token(config), 17)
                self.assertIn(expected, out.getvalue())
                self.assertNotIn(config.token, out.getvalue())

    async def test_smoke_uses_same_runner_and_requires_exact_reply(self):
        with tempfile.TemporaryDirectory() as temp:
            config = settings_at(Path(temp))
            seen = {}
            class MockRunner:
                def __init__(self, settings):
                    seen["settings"] = settings
                async def run(self, prompt, cancel):
                    seen["prompt"] = prompt
                    return Result("success", text="AGY ready.")
            with patch("manage.os.geteuid", return_value=1000), patch("manage.Runner", MockRunner), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(await smoke(config), 0)
            self.assertEqual(seen["prompt"], SMOKE_PROMPT)
            command = build_command(seen["settings"], SMOKE_PROMPT)
            self.assertEqual(command[command.index("--output-format") + 1], "stream-json")
            self.assertIn("--dangerously-skip-permissions", command)

    async def test_auth_quota_network_have_distinct_codes(self):
        with tempfile.TemporaryDirectory() as temp:
            config = settings_at(Path(temp))
            for category, expected in [("auth", 10), ("quota", 12), ("network", 13),
                                       ("permission", 14), ("unknown", 15)]:
                class MockRunner:
                    def __init__(self, settings):
                        pass
                    async def run(self, prompt, cancel):
                        return Result("error", category=category)
                with self.subTest(category=category), patch("manage.os.geteuid", return_value=1000), \
                     patch("manage.Runner", MockRunner), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(await smoke(config), expected)

    async def test_nonempty_but_wrong_smoke_response_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            config = settings_at(Path(temp))
            class MockRunner:
                def __init__(self, settings):
                    pass
                async def run(self, prompt, cancel):
                    return Result("success", text="Some unrelated response")
            with patch("manage.os.geteuid", return_value=1000), patch("manage.Runner", MockRunner), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertNotEqual(await smoke(config), 0)

    async def test_smoke_allows_root_by_default(self):
        with tempfile.TemporaryDirectory() as temp:
            config = settings_at(Path(temp))
            class MockRunner:
                def __init__(self, settings):
                    pass
                async def run(self, prompt, cancel):
                    return Result("success", text="AGY ready.")
            with patch("manage.os.geteuid", return_value=0), patch("manage.Runner", MockRunner), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(await smoke(config), 0)


class AuthLoginTests(unittest.TestCase):
    def test_official_terminal_login(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agy = home / "agy"
            agy.touch(mode=0o700)
            with patch("sys.stdin.isatty", return_value=True), \
                 patch("sys.stdout.isatty", return_value=True), patch("builtins.print"), \
                 patch("manage.subprocess.run", side_effect=[
                     subprocess.CompletedProcess([], 0, b"  --login   Sign in"),
                     subprocess.CompletedProcess([], 0),
                 ]) as run:
                self.assertEqual(auth_login(agy, home, home), 0)

            probe, login = run.call_args_list
            self.assertEqual(probe.args[0], [str(agy), "acp", "--help"])
            self.assertEqual(probe.kwargs["stdin"], subprocess.DEVNULL)
            self.assertEqual(login.args[0], [str(agy), "acp", "--login"])
            self.assertEqual(login.kwargs["cwd"], home)
            self.assertEqual(login.kwargs["env"]["HOME"], td)
            self.assertNotIn("stdin", login.kwargs)
            self.assertNotIn("stdout", login.kwargs)

    def test_login_uses_official_interactive_cli_when_acp_login_is_unavailable(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agy = home / "agy"
            agy.touch(mode=0o700)
            for help_result in (
                subprocess.CompletedProcess([], 0, b"generic agy help"),
                subprocess.CompletedProcess([], 2, b"unknown command"),
                subprocess.TimeoutExpired([str(agy), "acp", "--help"], 10),
            ):
                with self.subTest(help_result=help_result), \
                     patch("sys.stdin.isatty", return_value=True), \
                     patch("sys.stdout.isatty", return_value=True), patch("builtins.print"), \
                     patch("manage.subprocess.run", side_effect=[
                         help_result, subprocess.CompletedProcess([], 1),
                     ]) as run:
                    self.assertEqual(auth_login(agy, home, home), 1)
                    self.assertEqual(run.call_args.args[0], [str(agy)])

    def test_login_requires_a_terminal(self):
        with patch("sys.stdin.isatty", return_value=False), \
             patch("manage.subprocess.run") as run:
            with self.assertRaisesRegex(ConfigError, "交互式 SSH"):
                auth_login(Path("/agy"), Path("/root"), Path("/root"))
            run.assert_not_called()

    def test_login_dispatch_preserves_configured_paths(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            agy = home / "agy"
            config = home / "candidate"
            config.write_text("\n".join(f"{key}={value}" for key, value in (config_values() | {
                "AGY_PATH": str(agy),
                "AGY_HOME": td,
                "AGY_WORKSPACE": td,
            }).items()))
            for flags in (["--config", str(config)],
                          ["--agy", str(agy), "--home", td, "--workspace", td]):
                with self.subTest(flags=flags), patch("sys.argv", ["manage.py", "auth-login", *flags]), \
                     patch("manage.auth_login", return_value=0) as launch:
                    self.assertEqual(main(), 0)
                    launch.assert_called_once_with(agy, home, home)

    def test_oauth_environment_preserves_ssh_and_proxy_but_strips_secrets(self):
        with tempfile.TemporaryDirectory() as td:
            inherited = {
                "HOME": "/root",
                "PATH": "/bin:/usr/bin",
                "SSH_CLIENT": "1.2.3.4 5678 22",
                "SSH_CONNECTION": "1.2.3.4 5678 10.0.0.1 22",
                "SSH_TTY": "/dev/pts/1",
                "HTTPS_PROXY": "http://127.0.0.1:7890",
                "HTTP_PROXY": "http://127.0.0.1:7890",
                "ALL_PROXY": "socks5://127.0.0.1:1080",
                "NO_PROXY": "localhost,127.0.0.1",
                "TELEGRAM_BOT_TOKEN": "123456789:ABCdefGHIjklMNOpqrsTUVwxyz1234567",
                "BOT_TOKEN": "123456789:ABCdefGHIjklMNOpqrsTUVwxyz1234567",
                "SSH_AUTH_SOCK": "/tmp/ssh-secret/agent.123",
                "AWS_ACCESS_KEY_ID": "AKIAIOSFODNN7EXAMPLE",
                "OPENAI_API_KEY": "sk-secret123456",
            }
            env = oauth_environment(Path(td), inherited)
            self.assertEqual(env["HOME"], td)
            self.assertEqual(env["SSH_CLIENT"], "1.2.3.4 5678 22")
            self.assertEqual(env["SSH_CONNECTION"], "1.2.3.4 5678 10.0.0.1 22")
            self.assertEqual(env["SSH_TTY"], "/dev/pts/1")
            self.assertEqual(env["HTTPS_PROXY"], "http://127.0.0.1:7890")
            self.assertEqual(env["HTTP_PROXY"], "http://127.0.0.1:7890")
            self.assertEqual(env["ALL_PROXY"], "socks5://127.0.0.1:1080")
            self.assertEqual(env["NO_PROXY"], "localhost,127.0.0.1")
            self.assertNotIn("TELEGRAM_BOT_TOKEN", env)
            self.assertNotIn("BOT_TOKEN", env)
            self.assertNotIn("SSH_AUTH_SOCK", env)
            self.assertNotIn("AWS_ACCESS_KEY_ID", env)
            self.assertNotIn("OPENAI_API_KEY", env)

