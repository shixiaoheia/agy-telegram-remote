# Antigravity Telegram Remote

中文 | [English](README.en.md)

把你的 Telegram 私聊变成服务器上的 `agy` 远程工作台。

[![CI Tests](https://github.com/shixiaoheia/agy-telegram-remote/actions/workflows/tests.yml/badge.svg)](https://github.com/shixiaoheia/agy-telegram-remote/actions/workflows/tests.yml)
[![Telegram Channel](https://img.shields.io/badge/TG%E9%A2%91%E9%81%93-Xiaohei%E7%9A%84%E7%A7%98%E5%AF%86%E5%9F%BA%E5%9C%B0-2CA5E0?logo=telegram)](https://t.me/xiaoheidemimi)
[![BandwagonHost VPS](https://img.shields.io/badge/%E6%8E%A8%E8%8D%90VPS-%E6%90%AC%E7%93%A6%E5%B7%A5-red)](https://bandwagonhost.com/aff.php?aff=80815)

📢 **Telegram 社区**：[Xiaohei的秘密基地](https://t.me/xiaoheidemimi)（欢迎交流体验与反馈）
🚀 **VPS 推荐**：[搬瓦工 BandwagonHost（专属推广通道）](https://bandwagonhost.com/aff.php?aff=80815)

你在 Telegram 发一句话，机器人就会在你的 VPS 上调用 Google Antigravity CLI（`agy`）完成任务，并把结果发回 Telegram。

> 这是给自己或完全信任的人使用的工具。它能在服务器工作目录中执行 AI 任务，请不要把 Bot Token 或白名单权限交给陌生人。

**当前发布：[v2026.11.13.3](https://github.com/shixiaoheia/agy-telegram-remote/releases/tag/v2026.11.13.3)** · [更新日志](CHANGELOG.md)

本版模型菜单按当前 Google 账号动态刷新，并支持主管理员使用 `/update` 从 GitHub 更新机器人。旧安装需先使用本版安装脚本更新一次，再启用机器人内更新。

## 你能做什么

- 在手机上让 AI 查看、编写、修改代码或排查服务器问题。
- 按当前账号动态获取模型和思考强度：发送 `/model` 后直接点击按钮。
- 主管理员发送 `/update` 自动检查并安装 GitHub main 新版，发送 `/update status` 查看结果。
- 任务运行时看到安全的执行摘要，首次收到模型活动、开始生成回复和首次调用工具时及时更新，后续步骤每 5 秒汇总；展开阅读时保持内容不动，也可以随时点击“取消任务”。
- 任务较长时，Telegram 会持续显示“正在输入”；需要临时改方向可用 `/steer` 纠正。
- 发图片、日志或代码文件给机器人分析，单个文件最大 10 MB；同一组最多 10 个附件、合计 30 MB。
- 使用 `/history` 查看最近 10 条任务，并点开完整结果。
- 使用 `/queue` 管理等待中的文字任务；服务重启后，已保存的队列需要发起者确认才能继续。
- 在安装时配置代理节点，或稍后从一键脚本菜单添加、更换节点。

## 服务器配置

Telegram 服务需要 **64 位 Debian 12+ 或 Ubuntu 22.04+、x86-64 或 ARM64、运行中的 systemd、Python 3.10+ 和 root 或 sudo 权限**。官方 CLI 提供这两种架构的 Linux 安装包。项目需要支持 `stream-json` 输入和输出的 `agy`，项目文档记录的最低版本为 1.1.15。Windows、macOS 或旧设备可以通过 Telegram 使用部署在兼容 VPS 上的 Bot。 [Google CLI 安装](https://antigravity.google/docs/getting-started/?tab=cli) · [无界面接口](https://antigravity.google/docs/cli/headless/)

| 组件与测量场景 | Linux x86-64 | Linux ARM64 |
| --- | ---: | ---: |
| Bot 空闲长轮询常驻内存 | 约 34 MiB | 约 33 MiB |
| Bot 项目文件，每个版本 | 约 1 MiB | 约 1 MiB |
| 官方 `agy` 1.5.25 无界面冷启动峰值内存 | 约 231–234 MiB | 约 224–229 MiB |
| 官方 `agy` 1.5.25 下载包 / 解压后的程序 | 约 104 / 304 MiB | 约 95 / 285 MiB |

以上数据来自 Ubuntu 24.04、Python 3.12 的隔离测量。Bot 使用模拟 Telegram 长轮询，CLI 使用空的用户目录启动并运行到授权检查。两种安装方式使用同一个 Bot 和同一个官方 CLI。实际任务的内存随会话长度、附件和所调用的工具变化。磁盘还需容纳系统依赖、CLI 缓存、工作区、日志、旧版本和回退备份。选装的代理也有额外开销。 [双架构测量](https://github.com/shixiaoheia/agy-telegram-remote/actions/runs/47529931804) · [复测与插件验证](https://github.com/shixiaoheia/agy-telegram-remote/actions/runs/47530640767)

| 用途 | 建议起步配置 | 安装前可用磁盘 |
| --- | --- | --- |
| 单独使用官方 CLI，轻量文本任务 | 1 vCPU、1 GiB RAM | 至少 1 GiB |
| Bot + 官方 CLI，轻量文本任务 | 1 vCPU、1 GiB RAM | 至少 2 GiB |
| Bot + 官方 CLI，日常带附件或工具 | 2 vCPU、2 GiB RAM | 建议 5 GiB 以上 |

这些是项目给整机的起步建议。编译、大仓库、浏览器及长期存档按工作负载增加预算。低配 VPS 优先用无界面 CLI。

## 安装前准备

准备自己的 Telegram 数字 ID 和一个 Bot Token。在 [@BotFather](https://t.me/BotFather) 发送 `/newbot` 创建机器人。VPS 需要能访问 GitHub、Telegram 和 Google。Google 登录和模型使用取决于账号、地区和额度，个人账号额度由本人使用。 [Google 常见问题](https://antigravity.google/docs/faq/) · [Google 使用条款](https://antigravity.google/terms/)

## 安装方式

### 方式一 · 先装 Google 官方 Harness（推荐）

在 VPS 的交互式 SSH 终端使用运行机器人的 root 账户。按 [Google 官方步骤](https://antigravity.google/docs/getting-started/?tab=cli) 安装 `agy`，已装过的可以直接接入。

```bash
curl -fsSL https://antigravity.google/cli/install.sh -o google-agy-install.sh && bash google-agy-install.sh
```

官方 CLI 可以独立使用。需要从 Telegram 发任务时，再用下面的命令安装 Bot。

```bash
curl -fsSL https://raw.githubusercontent.com/shixiaoheia/agy-telegram-remote/main/install.sh -o install.sh && bash install.sh --use-existing-agy
```

默认复用保存的路径，首次安装通常是 `/root/.local/bin/agy`。如用 Google 安装器装到了其他 root 管理的目录，可运行 `bash install.sh --agy-path /绝对路径/agy`。已有有效的 Google 登录会复用。采用此方式后，项目的彻底卸载会保留独立的 CLI 与 Google 登录资料。

如果你的 `agy` 支持插件，也可以用下面的命令添加本项目的安装向导。

```bash
agy plugin install https://github.com/shixiaoheia/agy-telegram-remote
```

打开 `agy` 后输入 `/setup-telegram-remote`。向导给出 SSH 安装步骤，Telegram 服务由同一个 `install.sh` 部署。 [Google 插件安装](https://antigravity.google/docs/marketplace/?tab=cli#install-from-your-shell-agy-plugin)

### 方式二 · 项目一键安装

```bash
curl -fsSL https://raw.githubusercontent.com/shixiaoheia/agy-telegram-remote/main/install.sh -o install.sh && bash install.sh
```

全新安装选 `1`，脚本会在需要时安装官方 `agy`。已有安装选 `2` 更新，已有官方 CLI 时可选 `6` 接入。首次安装先询问代理，再提示输入 Bot Token 和 Telegram 数字 ID。Token 默认隐藏，错误格式可以当场重输，安装器会验证 Telegram 身份。

两种方式都通过 [Google 官方终端登录](https://antigravity.google/docs/install/?tab=cli#remote-ssh-oauth-flow) 完成首次授权或重新授权。按 CLI 提示在浏览器登录，再回到 SSH 终端。进入 `agy` 聊天界面时，登录完成后输入 `/exit` 返回安装向导。看到“安装成功”后，打开 Bot 私聊发送 `/start`，再发送 `/model`。

### 使用或更换代理节点

首次安装选择配置代理后，终端会隐藏节点链接输入；已经安装的用户重新运行一键脚本，选择 `4` 添加或更换节点，再按需选择 `2` 更新。旧版用户也可先配置节点，但获取脚本及代理管理程序需要能够访问 GitHub。支持常见 VLESS、VMess、AnyTLS、Trojan、Hysteria2 和 Shadowsocks 分享链接；不支持的参数会提示失败，不能保证兼容所有服务商的链接。VLESS Reality 链接中的默认 `spx=/` 和 TCP 的 `headerType=none` 可以直接使用；非默认且不支持的参数仍会被拒绝。为了保护连接，跳过 TLS 证书验证的链接会被拒绝。请使用自己信任的节点，不要把节点链接发到群聊或日志中。

代理仅为本项目启动本机回环地址的 HTTP 入口，Telegram、Google 授权和任务会使用它，不会修改 VPS 的系统级路由。节点配置只由 root 读取，但同机 root 用户及被授权执行的任务仍可能读取它；节点运营者可以观察连接目的地及流量元数据。本机其他用户也可能使用此无认证的回环代理。程序从 sing-box 官方发布页下载固定版本并校验 SHA-256，支持 x86-64 与 ARM64；首次下载项目和代理核心仍需要访问 GitHub。

脚本会分别显示节点到 Google 和 Telegram 的 HTTPS 连通结果与 HTTP 状态；HTTP 4xx/5xx 会提示检查。已有机器人配置时，还会通过候选节点检查 Telegram 身份与 webhook（不检测其他实例的轮询冲突）；首次安装则在填写 Token 后验证。HTTPS 连通不代表 Google 授权或模型调用成功，可在安装后通过 `/model` 检测模型，检测会消耗额度。更换期间机器人需要重启，运行中的任务可能中断且不会自动重跑；失败时尝试恢复旧设置，请按提示检查服务状态。首次安装在代理启用后失败时，代理配置会保留以便重新安装；彻底卸载会删除本项目管理的代理服务、配置及核心。

已有节点切换时保留本机端口，并在私有目录暂存原配置和服务状态；异常中断后，重新运行脚本并选择 `4`，管理程序会先尝试恢复原配置，之后可继续输入节点或留空退出。安装和更新会在发现未完成记录时提示先恢复；恢复记录包含旧节点凭据，权限为 `0600`，成功后删除；恢复需要手动进入菜单 `4`，不会在开机时自动执行。若此前机器人处于停止状态，节点配置成功后可选择是否启动。菜单会显示已安装的管理程序版本：可直接使用它离线恢复，或选择从 GitHub 下载所选版本；下载失败后可重新选择已安装版本。

配置了项目代理时，机器人启动前会检查代理环境和本机端口；代理未加载或不可用时停止启动并记录原因，避免无意中改用直连。此检查不验证账号资格，也无法保证进程运行期间代理始终可用。

安装或更新失败时，脚本会提示排查方向、是否已经尝试回退及当前能查询到的服务状态；如果状态无法确认，请使用提示中的状态与日志命令检查。

## 日常使用

直接在 Telegram 私聊机器人发送需求，例如：

```text
检查当前项目的报错，说明原因并修复。
```

任务开始后会有一张状态卡：

- 顶部引用块回显简短提问与附件名称，正文显示阶段、模型和耗时；
- 执行过程默认显示最近一步，点击“展开过程”查看最近六步安全摘要；
- 不显示模型的内部推理、Token、密码或文件内容；
- 点击“🛑 取消任务”可请求停止当前任务。

展开过程后进入阅读状态：当前内容不再被定时刷新或新步骤改写，后台任务照常执行。点“🔄 刷新过程”查看最新进度并保持展开；点“📥 收起过程”回到简洁视图并恢复自动更新。两个按钮与底部取消入口位置固定，任务结束后正文单独发送，原气泡显示最终状态。

如果任务还在运行，但你想补充或改变要求，发送：

```text
/steer 改为只检查登录模块，不要修改任何文件
```

机器人会先安全停止旧任务，完成进程清理后，自动用“原任务 + 最新修正”重新执行。含附件的任务为避免误用已清理的临时文件，请取消后重新发送附件和完整要求。

也可以在本人的纯文字任务运行时直接发送补充，点击“作为修正”可停止并修正当前任务，点击“排到下一项”可把补充原文加入队尾并查看位置，点击“忽略补充”可收起卡片。未确认时原任务继续执行；仅最新一条补充有效，5 分钟后失效，任务结束或进入结果保存、发送阶段后不能使用旧按钮。修正不会撤销旧任务已经发生的修改。

连续补充会更新同一张确认卡片；入队、忽略、过期、任务结束或提交修正后，卡片显示对应说明并收起按钮。

需要排队执行另一条文字任务时，发送 `/queue add <任务内容>`；其他白名单用户在工作目录忙碌时发送的文字任务也会进入队列。最多等待 3 个任务，前一项结束并清理后按顺序执行。发送 `/queue` 查看自己的任务并用按钮逐条取消，`/queue cancel` 取消自己的全部等待任务；运行中的任务仍用 `/cancel`。队首启动失败或服务重启后队列暂停，队首发起者检查后可发送 `/queue resume` 恢复，或者取消等待。重启前已保存的每个等待任务都需要其发起者在到达队首后单独确认。等待任务使用开始时的模型和会话设置，附件暂不支持排队。

等待任务正文会以 `0600` 保存在状态目录中；重启时超过结果保留期限的队列文件会被删除。确认不希望任务正文落盘时不要使用队列。为避免重复执行，任务启动前先从等待记录中移除：如果此时发生崩溃，队首任务可能丢失，需要用户检查实际情况后自行决定是否重发。Telegram 更新水位保存与入队之间的崩溃窗口也可能丢失新请求，无法保证恰好执行一次。结果正常保存失败时会尝试在服务账户主目录 `.agy-telegram-recovery` 中保存私有恢复副本；修复存储后发送 `/last`。如果两个位置都不可写，结果只保留在内存，重启会丢失。恢复目录与状态目录可能位于同一磁盘，磁盘满时无法保证备用副本成功；完全卸载后如不再需要，应在核对内容后手动删除该恢复目录。

发送 `/status` 可查看当前任务、阶段、已用时间、模型与部署版本；点击“刷新状态”更新原卡片，“详细信息”查看路径、权限和服务启动时间，也可直接发送 `/status details`。

安装器的 `check-ready` 用于启动阶段；长期运行时可使用以下检查确认当前进程最近一次成功轮询不超过 90 秒。单次检查失败可能是网络抖动、状态文件不可写或服务问题，不会自动重启服务：

```bash
pid=$(systemctl show agy-telegram-remote -p MainPID --value)
/usr/bin/python3 /opt/agy-telegram-remote/manage.py check-health --file /run/agy-telegram-remote/ready.json --pid "$pid"
```

任务结束后按“提问引用块 → Markdown 正文 → 统计引用块”展示。底部例如 `🤖 Gemini 3.8 Flash (Low) · ⏱ 43s`，下一行显示输入、输出和总 Token；避免顶部再次重复模型和统计。缺失的指标显示未提供，背景色和引用外观跟随 Telegram 客户端主题。

回复和历史保留原始 Markdown；发送到 Telegram 时转换为其支持的格式，显示标题、加粗/斜体、代码、原生引用、链接和列表。代码内容不会被当作表格或图示再次转换，长回复分页会保留完整的格式标签和转义字符。普通消息无法完整表达的表格会转为逐项字段，复杂或未完整闭合的语法保持可读文字；格式被明确拒绝时备用文本仍保留链接地址。这里不是完整的网页 Markdown 渲染器。

任务结束后，结果作为新消息发送，原进度卡收尾显示完成或异常状态；退出聊天后也能按 Telegram 和系统通知设置收到提醒。长回复继续分页，只有最后一页提供“查看结果”“最近任务”“新建对话”按钮。“查看结果”取回该次任务的已保存记录，不重新执行；旧按钮仍定位原任务。若结果发送失败或不完整，会提示已保存的结果及按钮和 `/last` 取回入口。后续页失败不会覆盖已经发送的首屏；网络结果不明时不重发答案。执行状态与发送状态分别记录，发送成功不代表任务执行成功。

如果服务器存储故障导致结果无法保存，机器人会暂时在内存中保留限长的结果，并提示先修复存储。之后发送 `/last`，系统先保存再发送，不重新运行任务；临时结果在服务重启后会丢失。该用户的新任务会等结果保存成功，其他用户不因此被全局暂停。

连续点击“查看结果”或发送 `/last` 时，同一结果发送期间及成功后的两秒内只发送一份，稍后仍能再次手动取回。“新建对话”按钮先显示“确认新建 / 保留当前对话”，90 秒内确认才清空记忆；若确认前对话已发生变化，需要重新确认。历史结果和累计用量保留，运行中确认会安排在当前任务结束后重置。直接发送 `/new` 或 `/reset` 仍按原规则执行。

`/usage` 的累计统计使用原生引用卡片；状态详情、帮助、文件列表和白名单统一标题与代码样式，路径、ID 和命令参数安全转义。

### 图片与文件

可以直接发送：截图、`.log` 日志、`.txt`、`.md`、`.json`、`.py`、`.js`、`.sh` 等常见文本和代码文件。
在 Telegram 中选中多张截图或多个文件作为同一组发送，机器人会收齐后用一次任务分析。每个附件最大 10 MB，一组最多 10 个、合计 30 MB。接收期间可发送 `/cancel` 放弃整组。

机器人会先确认，例如：

```text
已收到：日志文件「error.log」，1.2 MB。本次任务会读取它。
```

附件只会保存在当前任务的私有临时目录，任务结束后自动删除。
中文文件名会保留在接收提示和任务说明中，磁盘上仍使用安全文件名；显示名称会去除路径与控制字符。

任务运行中发送 `/new` 或 `/reset` 时，会在当前任务结束后清空对话记忆；下一条消息才会开启全新对话。

`/restart` 仅主管理员可用，需要等待任务结束或取消后的清理完成，附件接收、模型检测和修正任务交接期间也不能重启。清理失败导致服务暂停时，空闲后仍可使用此命令；服务以失败状态退出，由 systemd 清理服务进程组并重新启动。正在重启时暂不接收新任务，已保存的等待队列重启后暂停，等待队首发起者确认恢复。自定义 unit 需要保留 `Restart=on-failure` 和 `KillMode=control-group`。

任务内容通过标准输入交给 agy，不再写入启动 agy 的命令行参数。需要支持 stream-json 输入的 agy 1.1.15 或更新版本；旧版本不会回退为明文参数。

任务历史仍保留最近 10 条，并遵守原有单条回复保存上限；历史读取容量已覆盖多条长中文、Emoji 及 JSON 转义字符，旧版生成的合法大历史文件可以继续读取。

历史列表显示任务时间、模型简称和投递异常标记，方便区分同名任务；时间按列表注明的服务器本地时区显示。点击历史按钮仍只取回对应记录，不执行原任务。

## Telegram 指令

| 指令 | 用途 |
| --- | --- |
| `/start` | 查看欢迎页和快速开始说明 |
| `/model` | 点击选择模型，再选择思考强度 |
| `/model refresh` | 立即刷新当前登录账号的模型目录，不调用聊天模型 |
| `/mode` | 选择执行模式 |
| `/new` 或 `/reset` | 清空当前对话记忆，开始新会话 |
| `/status` | 查看任务概览，点击详情或刷新；`/status details` 查看完整信息 |
| `/cancel` | 取消当前任务 |
| `/queue` | 查看自己的等待任务和位置，可原地刷新、逐项取消或确认恢复队首。状态页的「我的队列」也可打开 |
| `/queue add <任务内容>` | 添加一个纯文字等待任务 |
| `/queue cancel` | 取消自己的全部等待任务 |
| `/queue resume` | 在队首启动失败或服务重启后，确认恢复自己的队首任务 |
| `/steer <修正内容>` | 停止当前纯文字任务，并按原任务加修正重新执行 |
| `/history` | 查看最近 10 条任务并打开完整结果 |
| `/last` | 重新查看最近一次任务结果 |
| `/usage` | 查看当前会话信息与历史累计 Token 统计 |
| `/language` | 选择当前用户的机器人界面语言（中文或英文） |
| `/help` | 查看完整指令说明 |

## 执行与恢复

- `/steer` 在旧任务清理和修正任务接手期间持续占用工作目录；新文本、相册和模型检测需要等待。交接期间发送 `/cancel` 会取消修正任务。
- 已记录工具活动的任务不会因容量错误重新提交原请求。取消、错误或中断不代表已经发生的修改被撤销。
- 执行结果先保存，再更新会话与用量；统计失败会单独提示。会话保存异常时暂停新任务，已保存结果仍可通过 `/last` 或历史取回。
- 长回复发送中出现格式拒绝时，只降级该页，不重新发送已成功页。网络结果不明时停止发送，可取回已保存结果。
- 服务中断后，任务会作为“已中断”补入最近 10 条历史；旧版没有标题的记录使用通用标题，不自动执行原任务。
- 更新失败回退时，部署版本记录会随旧程序一起恢复。

## 模型选择

发送 `/model`，机器人使用服务器已登录的 Google 账号运行官方 `agy models`，动态生成模型与思考档位按钮。菜单没有内置型号目录，也没有按版本写死的下架名单；Google 为该账号提供的新型号会随目录刷新出现，不需要为每次上新修改机器人代码。模型超过一页时自动分页。

打开菜单先显示缓存，首次打开会提示正在读取。后台读取后更新同一条消息，期间可以继续查看 /status。成功结果缓存 60 秒；点击“立即刷新”或发送 `/model refresh` 可跳过缓存。服务重启后首次打开菜单会重新读取。读取目录不发送聊天提示，不逐个调用模型。列表显示的模型不代表额度充足、地区已通过或请求一定成功；仍以 Google 的实际响应为准。底层 agy 若改变目录接口或输出格式，仍可能需要更新 CLI 或机器人。

刷新成功后用新目录替换旧目录，已移除的选项不再出现在菜单，旧按钮也不能选择。网络、登录或输出格式错误时保留上次成功目录，并明确标注缓存；从未获取成功时提示检查登录与 CLI 版本，不展示编造的候选模型。任务或附件处理期间使用缓存，空闲后再次打开会刷新。失败自动刷新间隔至少 15 秒，手动刷新可立即重试。

选择模型系列后，只显示目录实际提供的思考档位，包括新型号的 `xhigh` 等档位；完整型号已包含思考档位时，不再叠加 `--effort`。点击“返回模型”或“关闭”不改变选择。`/model <完整型号>` 可以直接选择；`/model flash`、`/model sonnet` 等快捷名称按当前目录顺序匹配，旧版本别名仅用于兼容历史设置。

“检测当前模型”或 `/model check` 是单独的可选调用检测，会消耗模型额度。检测使用固定回复提示，不改变所选模型；可用 `/status` 查看进度，发起者或主管理员可用 `/cancel` 取消。自动刷新和手动刷新目录均不会触发这种检测。历史消息上的“检测全部”仍按原有行为执行显式检测，新菜单不再提供此按钮。

刷新不自动替换已保存的模型，不改权限、历史或正在执行的任务。Google 返回容量或额度错误时不自动切换模型或重跑；请先核对已有执行结果再决定下一步。可参考[官方 CLI 模型查询说明](https://antigravity.google/docs/cli/headless/#select-a-model-effort-or-agent)。

若收到 `User location is not supported for the API use`，需检查服务器出口及 Google 账号所属地区，刷新目录不能保证解决。参见[官方 FAQ](https://antigravity.google/docs/faq/)。

## 机器人内更新

主管理员在机器人私聊发送 `/update`，即可检查本项目 GitHub `main` 的最新提交。有新版本时自动获取、运行完整离线自检和 Telegram 身份检查，再切换版本并重启；已是最新则直接告知，不重启。更新器在独立 systemd 服务内继续运行，停止旧机器人不会停止更新过程。

- `/update`：立即检查并更新；不接受仓库、分支、脚本或任意参数。
- `/update status`：查看最近一次更新结果，以及原版本、目标版本和实际版本。
- 更新前必须空闲：任务、附件处理、模型检测、等待队列和未恢复结果会阻止更新。更新及重启验证期间不接收新任务；重复命令不会重复部署。
- 复用原安装器的部署锁、固定提交、旧版备份和失败回退；新机器人必须通过初始化和长轮询就绪验证。普通更新失败时保留或恢复原版本，并验证运行状态；恢复无法确认时会明确报告，不假报成功。
- 结果只发送给配置里的主管理员；发送失败时仍保留私有更新记录，可用 `/update status` 查询。

**首次启用需要使用最新版安装脚本，在 VPS 更新一次包含本功能的版本**，以安装独立更新服务。此后通常只需在 Telegram 使用 `/update`。只会更新已经合并到 `main` 的机器人代码，未合并 PR 不会被拉取。此功能不监听 GitHub 推送，也不定时静默更新。

机器人更新会保留 Token、白名单、代理、Google 登录、权限模式、历史和模型偏好，不运行 Google 聊天检测，不安装或更新 Google CLI，也不运行系统软件升级。需要重新登录或更改系统依赖时，仍需在 VPS 单独处理。

## 更新

首次启用本版功能，登录 VPS 执行下面的固定版本命令：

```bash
curl -fsSL https://raw.githubusercontent.com/shixiaoheia/agy-telegram-remote/v2026.11.13.3/install.sh -o install.sh && bash install.sh --ref v2026.11.13.3
```

带 `--ref` 的命令会直接沿用现有配置执行更新。完成后发送 `/status` 核对部署版本，再打开 `/model` 检查动态菜单。以后 GitHub `main` 有新提交时，可直接在机器人私聊发送 `/update`。

在服务器运行：

```bash
curl -fsSL https://raw.githubusercontent.com/shixiaoheia/agy-telegram-remote/main/install.sh -o install.sh && bash install.sh
```

运行 `bash install.sh` 后先选择 `2) 更新`。更新复用已保存的 Bot Token、白名单、模型、权限和路径；仅缺少必要配置或 Google 授权失效时需要交互。需要改 Token 或白名单时使用 `bash install.sh --reconfigure`。脚本会先检查新版本；停止正在运行的服务前，显示任务可能中断的提示并询问是否继续。子进程检查只是即时快照，任务仍可能在检查后开始；未完成任务不会自动重跑。配额、网络或其他非授权自检失败时不会自动重新授权。需要直接进入更新流程时可使用 `bash install.sh --install`。

也可以运行 `bash install.sh --menu` 打开菜单：

```text
1) 安装
2) 更新
3) 彻底卸载
4) 添加或更换代理节点
5) 检查机器人和代理状态
0) 退出
```

## 彻底卸载

选择菜单 `3`，查看清理范围后输入 `y` 确认，或输入 `n` 取消。取消时不会停用或移除服务。非交互输入结束也会取消。

这会删除本项目的：

- systemd 服务和运行文件；
- 程序发布版本；
- Bot Token 配置、白名单、任务历史和模型偏好；
- 备份文件与 Bot 接收附件的临时目录；
- 如果有本安装器的安装标记，还会删除该 `agy` 和它的 Google 登录资料；独立安装或来源不明的 agy 和资料会保留。

卸载前会读取配置并显示默认和当前工作目录内的附件缓存路径；路径无法安全确认或含符号链接时停止清理。历史上其他工作目录的缓存不会自动搜索。为了避免误删你的项目，`/root` 工作目录和里面的代码、文件不会删除。自定义 systemd 配置、系统日志和不含凭据的部署锁文件也会保留。BotFather 里创建的 Telegram Bot 也不会被删除；如不再需要，请到 BotFather 手动删除。下载到当前目录的 `install.sh` 需自行删除。

## 常见问题

### 让 Telegram Agent 直接管理整个主机（完整 Root 权限）

管理员明确选择后，可用以下安装参数解除本项目的 systemd 文件系统、提权与能力限制：

```bash
bash install.sh --full-host-access --ref <完整提交SHA>
```

该选项保存 `AGY_HOST_ACCESS=full` 并开启工具自动审批，服务以 root 运行，关闭 `ProtectSystem`、`PrivateTmp`、`NoNewPrivileges`、`RestrictSUIDSGID`，不再设置受限的 `ReadWritePaths` 或清空能力集。Agent 可直接修改 `/usr/local/x-ui`、`/etc/x-ui` 等主机目录和管理系统服务，无需逐目录授权。

所有白名单用户都会获得主机 root 操作能力，包括删除文件和停服。Telegram 私聊与白名单身份验证仍然保留。主机/容器自身权限、只读磁盘、模型容量、网络和软件错误仍可能阻止任务；此选项不保证所有任务成功。

新安装默认为 `restricted`；普通升级保留已选模式。使用 `--restricted-host-access` 可恢复受限模式（保留原额外目录列表和自动审批设置）。`/status` 展示配置值，实际权限以 `systemctl show` 与任务内实测为准。已有自定义 systemd drop-in 不会被安装器擅自删除，可能继续施加限制。

### 能查看服务器，但 Agent 修改文件失败

查看成功不代表有写入权限。`/sys` 直接读取系统信息，不经过 Agent；安装自检也只验证固定文字回复，不验证文件修改。

先发送 `/status` 查看执行模式、工具自动审批和额外可写目录。三层限制分别处理：

1. **只给计划、不执行**：发送 `/mode code` 选择落地编辑。`/mode default` 跟随服务器上的 agy 设置，不保证自动编辑。
2. **`soft-denied` / 工具审批拒绝**：旧安装可能保留 `AGY_SKIP_PERMISSIONS=false`。无交互运行无法弹出审批窗口；可以配置 agy 的精确 `permissions.allow` 规则，或在完全信任的个人服务器上明确使用安装器 `--enable-auto-approve`。
3. **`Read-only file system` / `EROFS`**：服务默认启用 `ProtectSystem=strict`，仅允许 home、工作目录、状态目录及私有临时目录写入。即使 root、落地编辑和工具自动审批均已开启，`/etc`、`/opt` 等应用目录仍可能只读。

需要修改工作区外的应用文件时，先备份目标应用配置，再用 `--write-paths` 明确开放**具体且已存在的目录**。例如只管理 Nginx 配置（实际目录不同请替换）：

```bash
curl -fsSL https://raw.githubusercontent.com/shixiaoheia/agy-telegram-remote/main/install.sh -o install.sh && bash install.sh --write-paths /etc/nginx
```

多个目录以逗号分隔，例如 `--write-paths /etc/nginx,/opt/my-app`。此参数替换完整的额外目录列表；不传时保留旧列表，传 `--write-paths ''` 清空列表。不接受根目录、整个顶层目录、符号链接或不存在的目录，不会自动创建、改属主或放宽文件权限。升级仍保留原 Token、白名单和自动审批选择；只有确实需要开启所有工具审批时，才额外加 `--enable-auto-approve`。

这些目录对所有已授权白名单用户生效。`--write-paths` 只解除指定目录的 systemd 只读挂载限制，**不授予完整服务器管理权限**；文件权限、ACL、只读磁盘和 `CapabilityBoundingSet` 仍可能阻止操作。`Operation not permitted` 不应通过反复重新 Google 授权来解决。

更新后可在 SSH 中查看实际生效的服务限制（`/status` 展示的是配置值，额外 systemd drop-in 可能改变实际行为）：

```bash
systemctl show agy-telegram-remote -p ProtectSystem -p ReadWritePaths -p NoNewPrivileges -p CapabilityBoundingSet
```

再在 Telegram 用 `/mode code`，明确让 Agent 在已授权的测试目录创建一个无关紧要的测试文件，读回并核对内容。核实后自行删除测试文件；不要直接用生产配置测试。已有任务不会自动重跑，已经写入的内容不会自动恢复。

参考：[agy 无交互权限](https://antigravity.google/docs/cli/headless/#permissions-in-headless-mode)、[执行模式](https://antigravity.google/docs/cli/modes/)。

### 机器人不回复

重新运行一键脚本并选择 `5`（或运行 `bash install.sh --diagnose`），可查看机器人和项目代理状态。若提示 Telegram 409，请检查是否有其他设备使用同一个机器人接收消息，不要反复启动多个实例。诊断不会自动发送消息或重新执行任务。

服务重启时会丢弃离线期间积压的 Telegram 消息；诊断在本次启动检测到积压时会提示，未处理的任务不会自动执行。

先在服务器执行：

```bash
systemctl status agy-telegram-remote --no-pager
journalctl -u agy-telegram-remote -n 80 --no-pager
```

如果服务不是 `active`，先再次运行更新命令。若日志提示授权失效，在保存了 `install.sh` 的目录运行：

```bash
bash install.sh --reauth
```

### 模型无法使用

在 Telegram 发送 `/model refresh` 刷新账号目录后选择模型；需验证实际调用时使用“检测当前模型”。不同 Google 账号可用的模型可能不同。

### 我想停止任务

点击任务卡下面的“🛑 取消任务”，或发送 `/cancel`。已经写入工作目录的文件不会自动恢复。

## 目录说明

通常不需要手动修改这些目录：

| 路径 | 用途 |
| --- | --- |
| `/opt/agy-telegram-remote` | 当前运行的程序版本 |
| `/etc/agy-telegram-remote/config.env` | Bot Token 与白名单配置，仅 root 可读 |
| `/var/lib/agy-telegram-remote` | 任务记录、模型偏好与 Telegram 轮询状态 |
| `/var/backups/agy-telegram-remote` | 更新前的安全备份 |

## 安全提醒

- 只把自己的 Telegram 数字 ID 加入白名单。
- 不要把 Bot Token、Google 授权码、密码或私钥发到聊天记录、截图或公开仓库。
- AI 的执行结果需要你自己复核，特别是涉及删除文件、重启服务或修改生产配置的任务。

## 开发与测试

在 Debian 或 Ubuntu 上克隆项目后运行：

```bash
python3 -B -m unittest discover -s tests
```

项目使用 Python 标准库，无需安装第三方 Python 包。

## 致谢与支持

- 感谢开源项目 [whypuss/agy-telegram-bot](https://github.com/whypuss/agy-telegram-bot) 提供早期灵感与原型参考，也感谢 [Google agy 文档](https://antigravity.google/docs/cli/install/) 与 [Telegram Bot API](https://core.telegram.org/bots/api)。
- 📢 欢迎加入 [Xiaohei的秘密基地](https://t.me/xiaoheidemimi) 获取更新、交流使用体验和反馈问题。
- 🚀 如需稳定 VPS，可通过 [搬瓦工 BandwagonHost 专属邀请链接](https://bandwagonhost.com/aff.php?aff=80815) 支持项目。

⭐ 如果这个项目对你有帮助，欢迎在 GitHub 右上角点一个 Star 支持一下！

