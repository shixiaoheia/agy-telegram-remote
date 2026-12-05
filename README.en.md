# Antigravity Telegram Remote

[中文](README.md) | English

Control the Google Antigravity CLI (`agy`) in a private Telegram chat on your VPS. The bot runs tasks in a shared workspace and sends the results back to Telegram.

> This is a tool for you and people you fully trust. It can execute tasks on your server. Keep the bot token and whitelist private.

**Current release: [v2026.11.13.3](https://github.com/shixiaoheia/agy-telegram-remote/releases/tag/v2026.11.13.3)** · [Changelog](CHANGELOG.md)

This release adds account-based dynamic model discovery and owner-only `/update` from Telegram. Existing installations need one VPS update with the new installer before remote updates are available.

## Server requirements

The Telegram service requires **64-bit Debian 12+ or Ubuntu 22.04+, x86-64 or ARM64, a running systemd, Python 3.10+, and root or sudo access**. Google provides CLI builds for both Linux architectures. The project requires `agy` with `stream-json` input and output, supported from version 1.1.15. Use Telegram from your phone, laptop, or an older computer while the bot runs on a supported VPS. [Google CLI installation](https://antigravity.google/docs/getting-started/?tab=cli) · [Headless interface](https://antigravity.google/docs/cli/headless/)

| Component and measurement | Linux x86-64 | Linux ARM64 |
| --- | ---: | ---: |
| Idle bot RAM while long polling | About 34 MiB | About 33 MiB |
| Bot project files per version | About 1 MiB | About 1 MiB |
| Official `agy` 1.5.25 peak RAM at headless cold start | About 231–234 MiB | About 224–229 MiB |
| Official `agy` 1.5.25 download / extracted binary | About 104 / 304 MiB | About 95 / 285 MiB |

Measurements used Ubuntu 24.04 and Python 3.12. The bot polled a simulated Telegram API, and the CLI started with an empty home and ran up to its sign-in check. Both installation options run the same bot and official CLI. Active tasks use memory for their context, attachments, and tools. Allow extra disk for system packages, CLI caches, the workspace, logs, old releases, and backups. A managed proxy adds its own overhead. [Measurements for both architectures](https://github.com/shixiaoheia/agy-telegram-remote/actions/runs/47529931804) · [Repeat measurements and plugin validation](https://github.com/shixiaoheia/agy-telegram-remote/actions/runs/47530640767)

| Use | Suggested starting configuration | Free disk before setup |
| --- | --- | --- |
| Official CLI alone for light text tasks | 1 vCPU, 1 GiB RAM | At least 1 GiB |
| Bot + official CLI for light text tasks | 1 vCPU, 1 GiB RAM | At least 2 GiB |
| Bot + official CLI with regular attachments or tool use | 2 vCPU, 2 GiB RAM | 5 GiB or more |

These are project recommendations for the whole VPS. Budget more for builds, large repositories, browsers, and longer retention. Use the headless CLI on small instances.

## Before installation

Get a bot token from [BotFather](https://t.me/BotFather) and your numeric Telegram ID. Your VPS needs access to GitHub, Telegram, and Google. Antigravity access depends on the account, region, and quota. Individual Google entitlements are for the account holder. [Google FAQ](https://antigravity.google/docs/faq/) · [Google Terms of Service](https://antigravity.google/terms/)

## Installation

### Start with the official Google Harness (recommended)

Use the root account in an interactive SSH terminal on the VPS. Follow [Google's CLI installation steps](https://antigravity.google/docs/getting-started/?tab=cli) or use the official `agy` you already installed there.

```bash
curl -fsSL https://antigravity.google/cli/install.sh -o google-agy-install.sh && bash google-agy-install.sh
```

The official CLI can run on its own. When you want to send tasks through Telegram, use the following command to set up the bot.

```bash
curl -fsSL https://raw.githubusercontent.com/shixiaoheia/agy-telegram-remote/main/install.sh -o install.sh && bash install.sh --use-existing-agy
```

This uses the saved CLI path, usually `/root/.local/bin/agy` for a new installation. For a different root-controlled location, run `bash install.sh --agy-path /absolute/path/to/agy`. The installer reuses an active Google sign-in where available. A full project uninstall preserves the independent CLI and its login data.

If your CLI supports plugins, you can add the project's setup guide to Antigravity.

```bash
agy plugin install https://github.com/shixiaoheia/agy-telegram-remote
```

Open `agy` and enter `/setup-telegram-remote`. The guide provides SSH setup steps, and the same `install.sh` deploys the persistent Telegram service. [Google plugin installation](https://antigravity.google/docs/marketplace/?tab=cli#install-from-your-shell-agy-plugin)

### Use the project's one-step installer

```bash
curl -fsSL https://raw.githubusercontent.com/shixiaoheia/agy-telegram-remote/main/install.sh -o install.sh && bash install.sh
```

The installer uses Chinese prompts. Select `1` for a new installation, which installs official `agy` if needed. Select `2` to upgrade while keeping your settings, `3` to review removal, `4` to change a proxy, `5` to diagnose the service, `6` to connect an existing official CLI, or `0` to exit.

For a new installation the installer asks about a proxy, then requests the Bot Token and numeric Telegram ID. Token input is hidden by default. When Google sign-in is needed, follow the [official terminal flow](https://antigravity.google/docs/install/?tab=cli#remote-ssh-oauth-flow). If it opens the interactive chat, enter `/exit` after signing in to return to the installer. Once the service is ready, send `/start` and then `/model` in a private chat with the bot.

## Proxy nodes

The project supports selected share-link formats for VLESS, VMess, AnyTLS, Trojan, Hysteria2, and Shadowsocks. Unsupported options are rejected. Node links contain credentials: enter them only in the hidden terminal prompt, and do not publish them.

The managed proxy listens on loopback for this project; it does not change system-wide routing. The installer checks HTTPS connectivity and, if bot configuration already exists, checks the Telegram identity through the candidate node. Connectivity does not establish Google account eligibility or model quota. The proxy core is downloaded from the official release and checked against a pinned SHA-256 for x86-64 or ARM64; initial downloads still require GitHub access.

Replacing a node restarts the bot and may interrupt a task. Interrupted tasks are not automatically rerun. If switching fails, the manager attempts to restore the previous configuration. If a switch is interrupted, reopen menu `4` to recover; recovery is not performed automatically at boot.

## Using the bot

Send a text task, or attach screenshots, logs, or code files. Individual attachments are limited to 10 MB, with at most 10 files and 30 MB per group. The workspace is shared: allow only trusted users.

| Command | Purpose |
| --- | --- |
| `/start`, `/help` | Welcome and command list |
| `/language` | Select Chinese or English for your interface |
| `/model`, `/model refresh` | Select from the signed-in account catalog or refresh it without probing models |
| `/mode` | Select execution mode |
| `/status` | Check the current task |
| `/cancel` | Cancel the current task |
| `/queue` | View positions, refresh, cancel an item or resume your paused first task. Also accessible from **My queue** in `/status`. |
| `/queue cancel`, `/queue resume` | Cancel or resume your waiting tasks |
| `/steer <correction>` | Stop and restart the current text task with a correction |
| `/history`, `/last` | Retrieve saved results without rerunning them |
| `/new`, `/reset` | Start a new conversation |
| `/usage` | View usage statistics |
| `/restart` | Restart the service when idle (owner only) |

When you send more text during your own running text task, choose **Apply correction**, **Queue as a task**, or **Ignore**. Queuing adds the exact message to the end of the queue and shows its position. Up to three text tasks can wait in the queue; attachments cannot be queued. Saved waiting tasks are paused after a restart until their owners confirm. A crash can still lose a queued task. Messages received while the service is offline may be discarded at startup and are not automatically executed.

Language preference is saved per authorized user. Your task text, file names, model replies, and externally supplied error text remain in their original language. Historical records created before this update may contain older Chinese labels. The installer remains in Chinese.

The compact progress card updates when the model first responds or uses a tool. Later steps are grouped into five-second updates. Expand the card to read at your own pace and tap Refresh steps when ready.

Completed task results are sent as new messages, while the original progress card closes with the final status. Notifications follow your Telegram and device settings, including when you leave the chat. Long results remain paginated; saved results can be retrieved without rerunning the task.

## Troubleshooting

Run the installer and choose `5`, or run `bash install.sh --diagnose`, to inspect bot and managed proxy status. Telegram 409 can indicate another instance is polling the same bot. Check other devices before restarting; do not repeatedly launch competing instances.

```bash
systemctl status agy-telegram-remote --no-pager
journalctl -u agy-telegram-remote -n 80 --no-pager
```

Network connectivity, authorization, location, quota, and model availability are separate checks. Model checks consume quota. Task cancellation does not undo changes that have already happened.

## Security and testing

The bot and agy run as root and new installations enable automatic tool approval by default. The systemd restrictions are not a complete sandbox; an authorized user or a prompt-injected task can access sensitive files within the service's permissions. Read [SECURITY.md](SECURITY.md) before use. Never publish tokens, node links, Google authorization codes, or private keys.

Updates preserve settings and keep private backups under `/var/backups/agy-telegram-remote`. Review and manage old backups deliberately.

On a supported Linux system, run the offline checks with:

```bash
bash scripts/verify.sh
```

The project uses the Python standard library at runtime. Offline tests do not prove live Telegram or Google access. See [testing notes](docs/TESTING.md) and the [changelog](CHANGELOG.md) for detailed history.

## Credits

Thanks to [whypuss/agy-telegram-bot](https://github.com/whypuss/agy-telegram-bot), [Google agy documentation](https://antigravity.google/docs/cli/install/), and the [Telegram Bot API](https://core.telegram.org/bots/api).

Join the [Telegram community](https://t.me/xiaoheidemimi). The project also lists a [BandwagonHost referral link](https://bandwagonhost.com/aff.php?aff=80815) in the Chinese README.

### Dynamic model menu

`/model` reads `agy models` using the server's signed-in account. The bot ships no fixed model catalog or version blacklist. New models and reasoning variants appear automatically when the CLI returns them. The menu immediately shows the cached list or a loading message on first use. Background refresh updates the same card and leaves commands such as /status responsive. The catalog is cached for 60 seconds; `/model refresh` or **Refresh now** bypasses it. Restarting the service triggers a fresh lookup on the first open.

Listing sends no chat prompts. Visibility does not guarantee quota, regional eligibility, or a successful request. Failed lookups preserve a clearly marked cached snapshot; without a snapshot, no candidate models are invented. Busy tasks defer lookup until the menu is reopened while idle. Failed automatic lookups have a 15-second cooldown. An upstream CLI interface/format change can still require a software update.

The optional **Check current model** / `/model check` consumes quota and remains separate from catalog refresh. Existing selections, permissions, history and running tasks are preserved. Stale buttons cannot select models missing from the refreshed catalog. Large catalogs are paginated. Legacy version aliases are retained for old settings; family shortcuts follow the current catalog.

### Update from Telegram

After installing a version with this feature on the VPS once, the owner can send `/update` in private chat. It checks the fixed repository's `main` branch, pins its current commit, runs offline tests and a Telegram identity check before stopping the old bot, then deploys and verifies initialization and polling readiness. Up-to-date installations are not restarted. An independent systemd updater survives bot shutdown, reuses the installer's deployment lock and rollback, and sends the final result to the owner. `/update status` retrieves the durable result if notification fails.

Active tasks, attachments, model checks, waiting queues and unrecovered results block updates. Duplicate requests do not create concurrent deployments, and the new bot waits for readiness verification before accepting work. Only merged `main` code is used; arbitrary sources/arguments and unmerged PRs are not accepted. This is an explicit command, not a scheduled or push-triggered update.

Configuration, proxy, Google login, permissions, history and model choices are retained. No model prompts, Google CLI upgrade, OS package upgrade or reauthentication runs during a bot update. Changes to dependencies or login can still require VPS maintenance. Failure retains or restores the previous bot; unconfirmed recovery is reported explicitly.

To bootstrap this release on an existing VPS with its saved configuration:

```bash
curl -fsSL https://raw.githubusercontent.com/shixiaoheia/agy-telegram-remote/v2026.11.13.3/install.sh -o install.sh && bash install.sh --ref v2026.11.13.3
```

The explicit `--ref` bypasses the menu. Verify `/status` and `/model` afterward; future updates merged into `main` can be installed through `/update`.
