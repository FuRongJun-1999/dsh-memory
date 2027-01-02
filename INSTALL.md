# 灵枢安装与校验

## 1.1.4 群友试用包

[下载 Windows x64 ZIP](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.1.4/lingshu-1.1.4-windows-x64.zip) · [核对校验值](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.1.4)。在独立测试环境把压缩包完整解压到空文件夹，按[图解](V4_TRIAL.md#under-review)点 **开始使用 → 连接 DSH** 或 **连接 Codex**。已经用过旧版，请先看[按版本升级与回退](V4_TRIAL.md#preview-upgrade)。普通用户到这里就可以了。

**1.1.4 试用入口**　Windows x64，构建号 `45c5223af03e`，对应[工程提交 93d86cd](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/93d86cd563292b84f7e8dd989313e1658f4ff635)。本次 GitHub Release 不更新 npm。保留 1.0.10 的用户请看下文。

工作台直连验证了 Codex 0.180.0 和八个 DSH 版本，分别为 0.2.2-rc.5、0.3.0-rc.2、0.3.0-rc.3、0.3.0-rc.4、0.3.0-rc.5、0.4.0-rc.1、0.4.0-rc.2、0.4.1-alpha.1。[各入口实测记录](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/ff8086dc22e0e71d732039eb4d11367fd0ce7273/docs/V4_J_CHECKS.md#release-114)

准备换机时，在 **人格管理 → 备份与恢复** 点 **导出加密备份**。选 **带到另一台电脑** 留一份日常副本，或者在断开助手后选 **迁移并保留原库** 让新电脑接手。将备份和配套恢复文件分开放。到新机[核验并启用](BACKUP_PREVIEW.md)。本机工作库、本机备份和恢复前副本仍是明文。

本轮只对灵枢 0.12.1 做旧版兼容验收。对 1.0 起的测试小版本，请先逐个人格备份，保留原程序，按当前说明操作。

旧插件用户保留原入口、配置和资料。遇到 [#1194](https://github.com/FuRongJun-1999/dsh-memory/issues/1194) 或 [#1202](https://github.com/FuRongJun-1999/dsh-memory/issues/1202) 的版本提示时，不要放宽检查，直接使用 Windows 包的 **连接 DSH**。本次插件安装、更新与退回只用本机隔离的候选包验收。1.0.10 仅声明支持 0.2.2-rc.5 和 0.3.0-rc.5。原插件的资料和待批不会自动转入。

<details>
<summary>维护者核对 1.1.4 文件及 SHA-256</summary>

| 文件 | SHA-256 |
| --- | --- |
| [`build.json`](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.1.4/build.json) | `b2ab0eaa2292cbee975c5d7c1174eee16dd97780ad20209ab2325fcdffbea4a8` |
| [`lingshu-1.1.4-windows-x64.zip`](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.1.4/lingshu-1.1.4-windows-x64.zip) | `eca6f50d7868c2e6c1c75ed7139271aab69f1e103a5a1cb824f834be6f03882d` |
| [`lingshu_memory-1.1.4-py3-none-any.whl`](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.1.4/lingshu_memory-1.1.4-py3-none-any.whl) | `fc98fdcb4b2b85b12600ac3919ed3313763aff64b96d1229caaf07b8c9d0d26f` |
| [`lingshu_memory-1.1.4.tar.gz`](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.1.4/lingshu_memory-1.1.4.tar.gz) | `af76dc65e1da3eace1ed354a9e5fc68704ff713b2662a54f446e953e79d79626` |
| [`SHA256SUMS.txt`](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.1.4/SHA256SUMS.txt) | `363192737a0ba6d0bd3bdfb6680544c04bbe40de6453b8bd3695457205035675` |

以上仅供核对下载。无需手工填写。Windows 包未签名。请使用官方来源。程序缺件时请看[恢复说明](V4_TRIAL.md#check-111)。

</details>

## 继续使用 1.0.10

**[下载 Windows x64 便携包 1.0.10](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/lingshu-1.0.10-windows-x64.zip)**　确认文件名为 `lingshu-1.0.10-windows-x64.zip`。右键点击原压缩包，选 **全部提取**，解压到桌面的新文件夹，双击 **灵枢.exe**，确认窗口显示 **1.0.10**。

- 初次使用点 **开始使用 → 连接 DSH** 或 **连接 Codex**。有多套 DSH 时选平时打开的那套，再重开助手。已设置但找不到灵枢工具，请看[连接与修复](V4_TRIAL.md#连接断开与排查)。[四步试记一条](V4_TRIAL.md#第一次使用)。不用安装 Python 或插件。
- 如果提示 **Windows 限制了当前程序写入记忆**，请按[启动排查](V4_TRIAL.md#连接断开与排查)从原压缩包重新解压，保留已有记忆。
- 想带入正式版 1.0.9 的个人测试记忆，点 **从 1.0.9 升级**，跟着[升级和退回](V4_TRIAL.md#升级和退回)操作。不要用新文件覆盖旧目录。

1.0.10 沿用已核对的 pack-3。窗口的「单人格试用版」和包内「先读我」的构建时说明保持原样。早期两个同名包请勿混用。以下校验值仅适用于 1.0.10。[保留版 1.0.9 下载与校验](https://github.com/FuRongJun-1999/dsh-memory/blob/0cf47f748c68e77fcfa7d5203ab4d07999d4bdec/INSTALL.md#先确认包的用途)。

[返回门户](README.md) · [发布附件](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.10) · [升级和回退](UPGRADE.md)

想体验第一次记忆，请按[四步图解](V4_TRIAL.md#第一次使用)记一条虚构约定，再换个聊天查回。

<a id="which-memory"></a>
请始终解压到新文件夹，保留旧程序。1.0.10 可能无法发现上一次解压留下的多余文件。[1.1.4 试用版](V4_TRIAL.md#under-review)会在启动时核对完整文件清单，并将自动确认用的开发测试程序移出交付包。文件检查不能代替来源核对。遇到报错请重新全部提取，不要逐件删改文件。

## 以前装过灵枢，应该打开哪一份？

**第一次用就选第一行。** 下面几行只帮助已有资料的人找回原入口。不要为了多看到一个工具，再给同一助手装一套旧插件。

| 我想做什么 | 资料在哪、从哪里打开 | AI 能写吗 | 能用「记忆演化」吗 | 换了聊天怎么办 |
| --- | --- | --- | --- | --- |
| 现在让助手记住并查回 | [1.1.4 试用版](V4_TRIAL.md#under-review)或原有 1.0.10 本机实例。点 **开始使用 → 连接 DSH** 或 **连接 Codex** | 默认由你逐条批准，也可切换完全访问 | 能，在灵枢工作台 | 自动分配新会话，说明要接续的工作。仅限原聊天的内容不会跟过来 |
| 继续用旧个人资料库 | 原来选的资料夹里有 `journal.json`。[打开旧工作台](UPGRADE.md) 或用 `lingshu studio`。DSH 可通过[个人 MCP](MCP.md)查一项资料 | 默认只读。单独启用候选箱后，助手可以提议，由人决定 | 完整个人工作台提供六步演化，助手只读入口没有这个按钮 | 同一连接沿用限定事项，不会自动获得其他事项 |
| 查看受管账户 | 在本机授权台登记的账户目录。用原受管工作台打开 | 只允许被授予的操作，签发、查阅、写入、复核分别检查 | 受管工作台可查阅和复核，没有六步演化 | 新会话要单独取得资格 |
| 保留旧的 DSH 受管插件 | [兼容插件](#dsh-npm)连接指定受管账户，资料仍在那里 | 连接审批通过后也要有相应写权 | 插件不提供六步演化 | 核对绑定、会话与审批。个人模板只接受符合条件的新会话 |

授权台里叫「个人库」的开关指**受管账户里归某一主体的范围**（`self:主体`）。它不会打开旧个人工作台的文件夹。开启前要核对同一主体的其他会话。普通一键接入不需要登记主体或选择模板。

[从 cg / stg 找对应任务](UPGRADE.md#old-tasks) · [助手已经连接但查不到](V4_TRIAL.md#连接断开与排查) · [旧插件无法启用](#dsh-check)

旧授权台要你「登记会话」时，先分清资料归谁、这次谁动手。比如小岚请助手代记自己的约定，记忆主体是小岚，实际执行人是助手。请按[字段解释和五个示例](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/eddae049abc06878fb08250aa8a004b490eb45c3/docs/LOCAL_ACCESS.md#第一次登记会话怎么填)核对。查阅、写入和复核分别授权。

## 先确认包的用途

**以下文件和命令只适用于 1.0.10。** 初次试用 1.1.4 请看[新版图解](V4_TRIAL.md#under-review)。继续使用 1.0.10 时，下载 [1.0.10 便携包](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/lingshu-1.0.10-windows-x64.zip) 即可。Windows 工作台内置标准 MCP，使用 DSH 或 Codex 不需要运行后面的命令。若要核对文件，另存一份[校验清单](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/SHA256SUMS.txt)，与原始 ZIP 放在同一目录。

[历史测评条件与边界](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/69ab8b24dbebe5c321206beed3a67840a92728fe/docs/RELEASE_NOTES_1.0.6.md) · [已有资料先在停写副本上升级](UPGRADE.md)

| 文件 | 用途 |
| --- | --- |
| [`lingshu-1.0.10-windows-x64.zip`](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/lingshu-1.0.10-windows-x64.zip) | Windows x64 便携包，包含工作台和配套 MCP 服务 |
| [`lingshu_memory-1.0.10-py3-none-any.whl`](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/lingshu_memory-1.0.10-py3-none-any.whl) | Python 3.11+ 命令行、工作台、授权台。Python 接入 MCP 需另装依赖 |
| [`lingshu_memory-1.0.10.tar.gz`](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/lingshu_memory-1.0.10.tar.gz) | Python 源码包。维护者和离线影子库迁入需使用完整工程克隆 |
| [`build.json`](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/build.json)、[`SHA256SUMS.txt`](https://github.com/FuRongJun-1999/dsh-memory/releases/download/v1.0.10/SHA256SUMS.txt) | 构建环境、打包提交和附件摘要 |

Windows 与 Python 的打包提交为 [d78b6b67cfd97a9968113b3c942c0b8c7f39cdf2](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/d78b6b67cfd97a9968113b3c942c0b8c7f39cdf2)。门户的自动源码压缩包不能安装程序。安装包未签名，摘要只能核对下载内容。请从可信渠道核对发布者，遇到系统拦截先暂停。

便携包 ZIP 的 SHA-256 为 `8e7f018cfdb05ba3abd44978e88c38c9d8b0a45be9aa8ca371136d4d1030f85a`。内置及独立分发的 wheel 的 SHA-256 为 `fada9ba14f262532d31efaffb4ef55f5b52cf34b608fcdac3a045d242f785820`。清单本身的 SHA-256 如下。

```text
44e451c1db5a2b2e6574261324df951831898dfcd75ac1a68a3d27076aeb3334
```

PowerShell 示例核对便携包。选择其他附件时替换文件名。任何一步不一致都应停止。

```powershell
if ((Get-FileHash -LiteralPath .\SHA256SUMS.txt -Algorithm SHA256).Hash -ne '44e451c1db5a2b2e6574261324df951831898dfcd75ac1a68a3d27076aeb3334') { throw '清单不符' }
$name = 'lingshu-1.0.10-windows-x64.zip'
$actual = (Get-FileHash -LiteralPath $name -Algorithm SHA256).Hash
if ((Get-Content -LiteralPath .\SHA256SUMS.txt) -notcontains "$actual  $name") { throw '附件不符' }
```

Linux 可用 `sha256sum SHA256SUMS.txt` 比较上方摘要，再用 `sha256sum --check --ignore-missing SHA256SUMS.txt` 确认所选附件列为 OK。

## 可选的 Python 工作台

只用 Windows 按钮接入时，无需填写项目或持有人标识。若用旧命令遇到 `scope`，先核对 `--project` 和 `--owner`。每个标识总长 1 到 96 个字符。首位只能用英文字母或数字，后面还可用点、短横线或下划线，例如 `reading_club`。中文工作名可以照常使用。已有资料请沿用创建时的标识，也请核对选中的目录。[1.1.4 试用版](V4_TRIAL.md#under-review)会在格式有误时指出字段。

维护旧入口或使用命令行时，在存放 1.0.10 wheel 的新目录运行示例。使用独立的 `.venv-lingshu110` 环境。旧版 1.0.9 与早期同号试用包混装时可能保留原程序。1.0.10 使用独立版本号。

```powershell
python -m venv .venv-lingshu110
$Py = ".\.venv-lingshu110\Scripts\python.exe"
& $Py -I -m pip install --no-index --no-deps .\lingshu_memory-1.0.10-py3-none-any.whl
& $Py -I -B -m lingshu --version
& $Py -I -B -m lingshu studio --open
```

Linux 下使用以下命令。

```bash
python3 -m venv .venv-lingshu110
py=.venv-lingshu110/bin/python
"$py" -I -m pip install --no-index --no-deps ./lingshu_memory-1.0.10-py3-none-any.whl
"$py" -I -B -m lingshu --version
"$py" -I -B -m lingshu studio --open
```

版本应显示 `lingshu-memory 1.0.10`。也可以用虚拟环境内的 `lingshu1` 运行，避免同名命令冲突。

## 让助手只读一项个人记忆

以下是旧个人工作台的兼容入口。需要 AI 提议保存和订正时，可单独开启[候选箱](MCP.md#proposals)，由持有人在本机逐条核对。

只要宿主能启动本机 MCP 标准输入输出进程，就可以按[个人库通用接入教程](MCP.md)准备启动参数。教程含 Claude Desktop、VS Code 和 Codex 配置示例。这条路径只需要上面的 Python 环境和可选依赖，无需 DSH、npm 或受管账户。

## 原生 DSH 插件的隔离自检

在上面的 PowerShell 环境安装可选依赖。此步骤需要可信软件源。已安装 DSH 的用户将示例路径替换为包含所需 Node 依赖的 DSH 安装根目录。

```powershell
& $Py -I -m pip install ".\lingshu_memory-1.0.10-py3-none-any.whl[codex]"
& $Py -I -B -m lingshu.dsh_bridge check --dsh-root "本机的 DSH 安装根目录"
```

核对输出里的四项值，`status` 为 `PASS`，`synthetic` 为 `true`，`host` 为 `isolated`，`activation` 为 `BLOCK`。这说明临时账户自检通过，日常连接未启用。请继续阅读[受管账户](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/69ab8b24dbebe5c321206beed3a67840a92728fe/docs/MANAGED_MEMORY.md)、[本机授权](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/eddae049abc06878fb08250aa8a004b490eb45c3/docs/LOCAL_ACCESS.md)和[DSH 接入](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/eddae049abc06878fb08250aa8a004b490eb45c3/docs/DSH_INSTALLED.md)。使用 Codex 访问个人账本请走[工作台只读入口](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/69ab8b24dbebe5c321206beed3a67840a92728fe/docs/CODEX_STUDIO.md)。

<a id="dsh-npm"></a>
## DSH 兼容插件

| 已验证的 DSH | 宿主所需 Node.js |
| --- | --- |
| 0.2.2-rc.5 | ≥24.9.0 |
| 0.3.0-rc.5 | ^24.22.3 或 ≥26.13.1 |

在运行自检的同一个终端执行 `node --version`。系统默认的 24.18.0 能运行旧宿主，但不满足 0.3 的要求。两个版本均需明确绑定并通过会话审批。

[原生插件 @furongjun1999/dsh-memory 1.0.10](https://www.npmjs.com/package/@furongjun1999/dsh-memory/v/1.0.10) 与首页的「连接 DSH」分开使用。插件沿用 `next` 通道，发布时 `latest` 保留在 0.12.1。已有 0.12.x 用户请保留原版程序、配置和记忆库。**仅在新建的独立 npm 项目内执行。** 不要在现役 profile 原地升级。旧版命令、网页侧栏和配置不直接兼容。

```powershell
npm install --ignore-scripts --save-exact "@furongjun1999/dsh-memory@1.0.10"
node ./node_modules/@furongjun1999/dsh-memory/cli.mjs --version
```

本包随附上述同一份 Python wheel。安装时不会自动下载 Python 依赖、启用插件或迁移任何资料。第一次在这个项目试用时，准备 Python 3.11 或更新版本，再在同一目录执行以下命令。安装可选依赖需要可信软件源。

```powershell
python -m venv .venv-lingshu110
$Py = (Resolve-Path -LiteralPath ".\.venv-lingshu110\Scripts\python.exe" -ErrorAction Stop).Path
$Wheel = node ./node_modules/@furongjun1999/dsh-memory/cli.mjs wheel
& $Py -I -m pip install "${Wheel}[codex]"
```

自检时，把下面的“本机的 DSH 安装根目录”换成装有 DSH 及其 `node_modules` 的目录，保留引号。沿用上一步的 `$Py`。若已有装好正式版 1.0.10 和 `[codex]` 依赖的独立环境，直接把 `$Py` 设为该环境的 Python 绝对路径。

```powershell
$DshRoot = (Resolve-Path -LiteralPath "本机的 DSH 安装根目录" -ErrorAction Stop).Path
& $Py -I -m pip check
node ./node_modules/@furongjun1999/dsh-memory/cli.mjs check --python $Py --dsh-root $DshRoot
```

看到 `"status": "PASS"` 和 `"activation": "BLOCK"` 表示隔离自检成功，插件仍未启用。本轮分别用 Windows x64、Python 3.12、Node 24.18.0 搭配 DSH 0.2.2-rc.5，Node 24.22.3 搭配 DSH 0.3.0-rc.5。核对程序目录和 profile 解析的包确为同一版本。出现同名包冲突时保留原环境，改用干净的独立宿主。

连接须由持有人授权并在会话内明确审批。程序默认禁用。回退时先断开新会话，单独保留新增写入，使用原版程序与原资料目录。没有从新库向旧库自动反迁的承诺。

npm 压缩包 SHA-256 为 `ff6072b2d9912f29d8301ac7dccfafdabe2b32f1d6fe394b6f3616a278de9755`。它单独分发，不在 GitHub 五件附件清单里。

<a id="dsh-check"></a>
### 已有受管插件，卡在哪一步？

下表仅供维护兼容插件的人使用。普通用户点[连接 DSH](V4_TRIAL.md#under-review)即可。以上两套 DSH 的验证范围限于列出的版本。

| 看到什么 | 先核对什么 |
| --- | --- |
| 更新后出现 `core_mismatch` | 更新插件不一定会更新它实际调用的 Python 环境。先保留原环境，在独立测试项目用随包的核心和同一解释器做上面的自检。版本号相同也要核对文件及依赖。`pip check` 只检查 Python 依赖，仍要跑插件的 `check`。 |
| 自检通过，个人模板启动仍失败，或只看到 `invalid_binding` | 核对签发的配置目录、绑定文件和摘要。专用启动器要在启动 DSH **之前**传入与签发目录完全一致的 `LINGSHU_DSH_PROFILE`。另开终端设置不会改变已运行进程。绑定文件不能自己证明它来自哪个宿主。 |
| 能启动却没有连接审批卡 | 已登记、曾停用、恢复、分支、委派或已有历史的会话不能借模板重新申请。保留原窗口，另开全新的顶层聊天，第一句发普通文字，核对卡片后再决定。不要清空旧历史。 |
| 统一工作台提示 `access` | 这个入口要求个人库所有者、受管主体、执行人和人类持有人一致。想查看 AI 主体的资料，请使用下方的独立查阅入口。 |

**只查受管资料**　先到[本机授权台](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/eddae049abc06878fb08250aa8a004b490eb45c3/docs/LOCAL_ACCESS.md)核对已有的人类查阅会话、该主体全部会话的读权和原件受众。仅查阅无需授予写入或复核权。有合格会话后，用 `lingshu managed` 打开对应账户、主体和该会话，只能看到两边都允许的原件。没有合格会话时请先停下，由持有人另行核定。不要改库主、借用 AI 的会话或把人类会话交给 AI。

<a id="history"></a>
## 在 DSH 里接着上次的话题

先用上面的命令在隔离环境完成安装和自检。持有人按[绑定与接续指南](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/eddae049abc06878fb08250aa8a004b490eb45c3/docs/DSH_INSTALLED.md)准备本人账户、授权、独立 profile 和绑定文件。下列选项追加在指南的 `personal` 命令后面。默认不导入。

| 你想做什么 | 由持有人设置 |
| --- | --- |
| 换窗口继续用本人的库 | 设一次本人模板。新开普通顶层会话，用 `ask` 策略发送第一条正常文字，核对审批卡后确认。若需重试，先发 `/lingshu-connect` 再发一条正常文字 |
| 只想临时看看原话 | 开启 `--history`，按指南分享或指定会话，无须写入情景日记 |
| 想让灵枢以后还能找回 | 确认模板来源登记有本人库写权，使用 `--import-history --history-source "场馆=anchor"`，将 anchor 换成核对过的会话号。可逐份指定 1 至 32 个来源 |

例如你指定了排练的旧窗口，在新窗口确认连接后用 `/lingshu-status` 看来源数、总段数和新增段数。原样重连应新增 0 段。可以让助手用 `lingshu_diary` 查“排练”，再根据返回编号核对原话。长问句可能查不到，先试短词。带主语的取消句可能没有取消标记，请读前后文再定。

自动整理只涵盖指定来源的合格用户和助手文字。导入项仅供未验证参考，不自动写入知识或自我。连接审批、来源可用性和撤权仍然有效。断开窗口不会擦除已保存的资料。旧版侧栏、命令和日常配置不会随安装切换。
