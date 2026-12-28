# 灵枢安装与校验

**已拿到 1.0.10 试用包**　确认文件名为 `lingshu-1.0.10-windows-x64.zip`。右键点击原压缩包，选 **全部提取**，解压到桌面的新文件夹，双击 **灵枢.exe**，确认窗口上写着 **1.0.10**。

- 初次使用点 **开始使用 → 连接 DSH** 或 **连接 Codex**。有多套 DSH 时选平时打开的那套，再重开助手。已设置但找不到灵枢工具，请看[连接与修复](V4_TRIAL.md#连接断开与排查)。[四步试记一条](V4_TRIAL.md#第一次使用)。不用安装 Python 或插件。
- 如果提示 **Windows 限制了当前程序写入记忆**，请按[启动排查](V4_TRIAL.md#连接断开与排查)从原压缩包重新解压，保留已有记忆。
- 想带入正式版 1.0.9 的个人测试记忆，点 **从 1.0.9 升级**，跟着[升级和退回](V4_TRIAL.md#升级和退回)操作。不要用新文件覆盖旧目录。

**正式版 1.0.9**　以下下载与校验值只适用于已发布的 1.0.9。1.0.10 尚未发布。

[返回门户](README.md) · [发布附件](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.9) · [升级和回退](UPGRADE.md)

安装完成后，用[雨天见面的图解练习](FIRST_MEMORY.md)试一次保存、重开、改期和查回旧版。

## 先确认包的用途

**首次使用 Windows x64**　把 [1.0.9 便携包](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.9/lingshu-1.0.9-windows-x64.zip) 和 [校验清单](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.9/SHA256SUMS.txt) 保存到同一个新目录。核对通过后完整解压，双击 **灵枢.exe**，按[雨天见面图解](FIRST_MEMORY.md)操作。只用本机工作台时，到这里就够了。

[历史测评条件与边界](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/RELEASE_NOTES_1.0.6.md) · [已有资料先在停写副本上升级](UPGRADE.md)

| 文件 | 用途 |
| --- | --- |
| `lingshu-1.0.9-windows-x64.zip` | Windows x64 个人工作台，解压后从独立目录启动灵枢，先用练习资料 |
| `lingshu_memory-1.0.9-py3-none-any.whl` | Python 3.11+ 命令行、工作台、授权台。接入 MCP 需另装依赖 |
| `lingshu_memory-1.0.9.tar.gz` | Python 包源码。维护者和离线影子库迁入需使用完整工程克隆 |
| `build.json`、`SHA256SUMS.txt` | 构建环境、工程提交及上述文件的校验清单 |

工程提交为 [b415e9476dcc2b7ae761e152a516d3f1bfbabe7e](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e)。门户的自动源码压缩包不能安装程序。安装包未签名，摘要只能核对下载内容。请从可信渠道核对发布者，遇到系统拦截先暂停。

在独立下载目录保存清单和所选附件。清单本身的 SHA-256 如下。

```text
f385cff9bdf8c8fdbc1e9de4ee059021de72d58452263a522db9467acf6d5003
```

PowerShell 示例核对便携包。选择其他附件时替换文件名。任何一步不一致都应停止。

```powershell
if ((Get-FileHash -LiteralPath .\SHA256SUMS.txt -Algorithm SHA256).Hash -ne 'f385cff9bdf8c8fdbc1e9de4ee059021de72d58452263a522db9467acf6d5003') { throw '清单不符' }
$name = 'lingshu-1.0.9-windows-x64.zip'
$actual = (Get-FileHash -LiteralPath $name -Algorithm SHA256).Hash
if ((Get-Content -LiteralPath .\SHA256SUMS.txt) -notcontains "$actual  $name") { throw '附件不符' }
```

Linux 可用 `sha256sum SHA256SUMS.txt` 比较上方摘要，再用 `sha256sum --check --ignore-missing SHA256SUMS.txt` 确认所选附件列为 OK。

## 用 Python 体验个人工作台

以下示例在存放 1.0.9 wheel 的新目录中运行。使用独立的 `.venv-lingshu109` 环境。早期单人格试用构建也曾标为 `1.0.9`，两种旧包相互安装时 pip 可能保留原程序。请用干净环境核对正式版。1.0.10 已采用独立版本号。退出练习后，临时记录不保存。

```powershell
python -m venv .venv-lingshu109
$Py = ".\.venv-lingshu109\Scripts\python.exe"
& $Py -I -m pip install --no-index --no-deps .\lingshu_memory-1.0.9-py3-none-any.whl
& $Py -I -B -m lingshu --version
& $Py -I -B -m lingshu studio --open
```

Linux 下使用以下命令。

```bash
python3 -m venv .venv-lingshu109
py=.venv-lingshu109/bin/python
"$py" -I -m pip install --no-index --no-deps ./lingshu_memory-1.0.9-py3-none-any.whl
"$py" -I -B -m lingshu --version
"$py" -I -B -m lingshu studio --open
```

版本应显示 `lingshu-memory 1.0.9`。也可以用虚拟环境内的 `lingshu1` 运行，避免同名命令冲突。

## 让助手只读一项个人记忆

建议先只读。需要 AI 提议保存和订正时，1.0.9 的 Python 包可单独开启[候选箱](MCP.md#proposals)，由持有人在本机逐条核对。

只要宿主能启动本机 MCP 标准输入输出进程，就可以按[个人库通用接入教程](MCP.md)准备启动参数。教程含 Claude Desktop、VS Code 和 Codex 配置示例。这条路径只需要上面的 Python 环境和可选依赖，无需 DSH、npm 或受管账户。

## 接入 DSH 前，先在隔离环境自检

在上面的 PowerShell 环境安装可选依赖。此步骤需要可信软件源。已安装 DSH 的用户将示例路径替换为包含所需 Node 依赖的 DSH 安装根目录。

```powershell
& $Py -I -m pip install ".\lingshu_memory-1.0.9-py3-none-any.whl[codex]"
& $Py -I -B -m lingshu.dsh_bridge check --dsh-root "本机的 DSH 安装根目录"
```

核对输出里的四项值，`status` 为 `PASS`，`synthetic` 为 `true`，`host` 为 `isolated`，`activation` 为 `BLOCK`。这说明临时账户自检通过，日常连接未启用。请继续阅读[受管账户](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MANAGED_MEMORY.md)、[本机授权](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/LOCAL_ACCESS.md)和[DSH 接入](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/DSH_INSTALLED.md)。使用 Codex 访问个人账本请走[工作台只读入口](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/CODEX_STUDIO.md)。

<a id="dsh-npm"></a>
## DSH 插件单独试用

| 已验证的 DSH | 宿主所需 Node.js |
| --- | --- |
| 0.2.2-rc.5 | ≥24.9.0 |
| 0.3.0-rc.5 | ^24.22.3 或 ≥26.13.1 |

在运行自检的同一个终端执行 `node --version`。系统默认的 24.18.0 能运行旧宿主，但不满足 0.3 的要求。两个版本均需明确绑定并通过会话审批。

[同名 npm 包 1.0.9](https://www.npmjs.com/package/@furongjun1999/dsh-memory/v/1.0.9) 使用 `next` 通道，发布时 `latest` 保留在 0.12.1。已有 0.12.x 用户请保留原版程序、配置和记忆库。**仅在新建的独立 npm 项目内执行。** 不要在现役 profile 原地升级。旧版命令、网页侧栏和配置不直接兼容。

```powershell
npm install --ignore-scripts --save-exact "@furongjun1999/dsh-memory@1.0.9"
node ./node_modules/@furongjun1999/dsh-memory/cli.mjs --version
```

本包随附上述同一份 Python wheel。安装时不会自动下载 Python 依赖、启用插件或迁移任何资料。第一次在这个项目试用时，准备 Python 3.11 或更新版本，再在同一目录执行以下命令。安装可选依赖需要可信软件源。

```powershell
python -m venv .venv-lingshu109
$Py = (Resolve-Path -LiteralPath ".\.venv-lingshu109\Scripts\python.exe" -ErrorAction Stop).Path
$Wheel = node ./node_modules/@furongjun1999/dsh-memory/cli.mjs wheel
& $Py -I -m pip install "${Wheel}[codex]"
```

自检时，把下面的“本机的 DSH 安装根目录”换成装有 DSH 及其 `node_modules` 的目录，保留引号。沿用上一步的 `$Py`。若已有装好正式版 1.0.9 和 `[codex]` 依赖的独立环境，直接把 `$Py` 设为该环境的 Python 绝对路径。

```powershell
$DshRoot = (Resolve-Path -LiteralPath "本机的 DSH 安装根目录" -ErrorAction Stop).Path
node ./node_modules/@furongjun1999/dsh-memory/cli.mjs check --python $Py --dsh-root $DshRoot
```

看到 `"status": "PASS"` 和 `"activation": "BLOCK"` 表示隔离自检成功，插件仍未启用。1.0.9 发布时使用 Windows x64、Python 3.12、Node 24.22.3 分别验证过表中的两个宿主。核对程序目录和 profile 解析的包确为同一版本。出现同名包冲突时保留原环境，改用干净的独立宿主。

连接须由持有人授权并在会话内明确审批。程序默认禁用。回退时先断开新会话，单独保留新增写入，使用原版程序与原资料目录。没有从新库向旧库自动反迁的承诺。

npm 压缩包 SHA-256 为 `73c149b19e8d7ffc89ebad1dba87816c63b83cea00355fdea2ec395b8ee5278f`。它单独分发，不在 GitHub 五件附件清单里。

<a id="history"></a>
## 在 DSH 里接着上次的话题

先用上面的命令在隔离环境完成安装和自检。持有人按[绑定与接续指南](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/DSH_INSTALLED.md)准备本人账户、授权、独立 profile 和绑定文件。下列选项追加在指南的 `personal` 命令后面。默认不导入。

| 你想做什么 | 由持有人设置 |
| --- | --- |
| 换窗口继续用本人的库 | 设一次本人模板。新开普通顶层会话，用 `ask` 策略发送第一条正常文字，核对审批卡后确认。若需重试，先发 `/lingshu-connect` 再发一条正常文字 |
| 只想临时看看原话 | 开启 `--history`，按指南分享或指定会话，无须写入情景日记 |
| 想让灵枢以后还能找回 | 确认模板来源登记有本人库写权，使用 `--import-history --history-source "场馆=anchor"`，将 anchor 换成核对过的会话号。可逐份指定 1 至 32 个来源 |

例如你指定了排练的旧窗口，在新窗口确认连接后用 `/lingshu-status` 看来源数、总段数和新增段数。原样重连应新增 0 段。可以让助手用 `lingshu_diary` 查“排练”，再根据返回编号核对原话。长问句可能查不到，先试短词。带主语的取消句可能没有取消标记，请读前后文再定。

自动整理只涵盖指定来源的合格用户和助手文字。导入项仅供未验证参考，不自动写入知识或自我。连接审批、来源可用性和撤权仍然有效。断开窗口不会擦除已保存的资料。旧版侧栏、命令和日常配置不会随安装切换。
