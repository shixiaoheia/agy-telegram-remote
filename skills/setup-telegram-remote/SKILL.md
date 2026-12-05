---
name: setup-telegram-remote
description: Guides the owner through setting up Antigravity Telegram Remote on a Linux VPS using an existing official agy installation. Use for installation, host compatibility, or setup troubleshooting.
---

Guide the owner in their language. Use the [project README](https://github.com/shixiaoheia/agy-telegram-remote#readme) for current requirements and resource estimates.

1. Check that the target VPS runs 64-bit Debian 12+ or Ubuntu 22.04+ with systemd and an official `agy` installed under the account running the bot. The current service runs under root. The owner's phone or laptop can access the bot through Telegram.
2. On the VPS, have the owner run the command below in their interactive SSH terminal. The terminal is where the project collects the Bot Token and where the official CLI prompts for Google login. Keep tokens and authorization codes out of the chat.

   ```bash
   curl -fsSL https://raw.githubusercontent.com/shixiaoheia/agy-telegram-remote/main/install.sh -o install.sh
   bash install.sh --use-existing-agy
   ```

   For an official binary in a custom location, use `bash install.sh --agy-path /absolute/path/to/agy`. The project installer creates the persistent Telegram service.
3. After the installer reports readiness, have the owner send `/start`, then `/model` to the bot in a private chat. For an existing installation, check `/status` and confirm the old history and model selection are visible.
