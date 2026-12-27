# 安装与校验 · 1.0.9

[返回门户](README.md) · [发布附件](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.9) · [升级和回退](UPGRADE.md)

安装完成后，用[雨天见面的图解练习](FIRST_MEMORY.md)试一次保存、重开、改期和查回旧版。

<a id="which-memory"></a>
## 谁来记，谁来确认？

**个人资料库适合人整理、助手查阅或提案。受管账户适合助手长期按授权读写。** DSH 插件把宿主会话接到受管账户，本身不另存一套灵枢记忆。用同一个名字也不会把两边的数据同步起来。

| 入口和用途 | 资料放在哪里 | AI 怎样使用 | 换窗口怎么办 |
| --- | --- | --- | --- |
| `studio` 个人工作台，自己核对原文、订正和整理知识 | `--workspace` 指向的个人资料夹。无目录的练习随进程结束 | 人在页面上操作。只有这里提供完整的[六步记忆演化](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MEMORY_EVOLUTION.md) | 持久库重开原目录即可 |
| [本机 MCP](MCP.md)，让助手查个人笔记 | 同一份个人资料库，限定事项与部件 | 默认只读。另开[候选箱](MCP.md#proposals)可提新增或修订，持有人确认后才记账 | 宿主沿用原配置和有效锚点，不用登记 DSH 会话。仍受宿主的工具授权限制 |
| `managed` 受管工作台，分开登记、查阅和复核 | `--home` 账户目录，保留授权、原件和数据库 | 人按已登记会话的权限查看和处理。插件写入和核准是两件事 | 核对主体与执行人，新会话须有自己的资格 |
| [DSH 原生插件](#dsh-npm)，让助手接续日常工作 | 绑定的受管账户及获准范围。模板里的「个人库」指 `self:主体` | 普通写入须同时获写权、启用写通道并批准连接。写入先标未核验。旧对话整理另需[来源授权](#history) | 固定绑定不跟随新窗口。模板只给全新、未登记的顶层会话申请资格，每个窗口仍要确认 |
| `unified`，本人合看两库 | 显式绑定两侧资料，原权限分别核对 | 默认只读，限个人库所有者、受管主体、人类执行人和持有人一致且满足本人范围等限制 | 重新核验本人凭据和会话。不能借持有人身份查看另一主体 |

**我装了插件，为什么没有「记忆演化」？** 这六步需要在完整个人工作台里由人核对来源、决定是否修订。受管页面和 DSH 只开放各自获准的操作。要试六步，启动 `python -I -B -m lingshu studio --open`，先用示例练习。不要把受管目录当作个人资料夹打开。

## 先确认包的用途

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

在新目录运行。不要复用旧 npm 命令或旧环境。退出练习后，临时记录不保存。

```powershell
python -m venv .venv-lingshu106
$Py = ".\.venv-lingshu106\Scripts\python.exe"
& $Py -I -m pip install --no-index --no-deps .\lingshu_memory-1.0.9-py3-none-any.whl
& $Py -I -B -m lingshu --version
& $Py -I -B -m lingshu studio --open
```

Linux 下使用以下命令。

```bash
python3 -m venv .venv-lingshu106
py=.venv-lingshu106/bin/python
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

应看到 `PASS`、`synthetic=true`、`host=isolated` 和 `activation=BLOCK`。这说明临时账户自检通过，日常连接未启用。请继续阅读[受管账户](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/MANAGED_MEMORY.md)、[本机授权](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/LOCAL_ACCESS.md)和[DSH 接入](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/DSH_INSTALLED.md)。使用 Codex 访问个人账本请走[工作台只读入口](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/b415e9476dcc2b7ae761e152a516d3f1bfbabe7e/docs/CODEX_STUDIO.md)。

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

本包随附上述同一份 Python wheel。安装时不会自动下载 Python 依赖、启用插件或迁移任何资料。先阅读包内 README，创建独立虚拟环境安装随附 wheel 的 `[codex]` 依赖，再运行 `dsh-memory check`。本轮使用 Windows x64、Python 3.12、Node 24.22.3 分别验证了两个宿主。核对程序目录和 profile 解析的包确为同一版本。出现同名包冲突时保留原环境，改用干净的独立宿主。

连接须由持有人授权并在会话内明确审批。程序默认禁用。回退时先断开新会话，单独保留新增写入，使用原版程序与原资料目录。没有从新库向旧库自动反迁的承诺。

npm 压缩包 SHA-256 为 `73c149b19e8d7ffc89ebad1dba87816c63b83cea00355fdea2ec395b8ee5278f`。它单独分发，不在 GitHub 五件附件清单里。

<a id="dsh-check"></a>
### 插件已更新，为什么还不能用？

| 卡在哪一步 | 在隔离环境怎么查 |
| --- | --- |
| 启用时报 `core_mismatch` | 插件管理器更新了 npm 目录，不会升级配置里 `python` 指向的虚拟环境。保留旧环境，在新版插件目录核验随包 wheel，再用新解释器装齐 `[codex]` 依赖。版本号相同但文件不同也会被拒绝 |
| 本人模板在启动时报 `invalid_binding` | 核对绑定文件及其摘要。启动专用 DSH 进程时设置 `LINGSHU_DSH_PROFILE`，值须和签发时配置目录的绝对路径逐字一致。不要写入系统全局变量 |
| 模板已加载但没弹审批卡 | 用未登记、从未恢复的新顶层窗口。来源会话、恢复的旧窗口、分支和委派会话不继承模板。已登记的合格会话另用单独的固定绑定 |
| 想在统一工作台看助手名下的记录 | `unified` 限持有人本人。另在授权台查看该主体是否已有获准的人类执行会话，用 `managed` 按原权限查阅。不要改个人库所有者来适配 |

在上面的独立 npm 测试项目中，用 PowerShell 逐行操作。令 `$Py` 指向全新 Python 3.11+ 虚拟环境中的解释器绝对路径，`$DshRoot` 指向受信任的 DSH 程序根目录。安装依赖需要可信软件源。

```powershell
$CLI = (Resolve-Path -LiteralPath './node_modules/@furongjun1999/dsh-memory/cli.mjs').Path
$Wheel = node $CLI wheel
if ($LASTEXITCODE -ne 0) { throw "随包核心校验失败" }
& $Py -I -B -m pip install "$($Wheel)[codex]"
if ($LASTEXITCODE -ne 0) { throw "安装失败" }
& $Py -I -B -m pip check
if ($LASTEXITCODE -ne 0) { throw "依赖不完整" }
node $CLI check --python $Py --dsh-root $DshRoot
```

通过后仍要核对宿主配置实际使用的解释器。自检不会替换现役设置。登记时先分清谁是记忆主体、谁来操作、谁签发授权。普通助手选 AI，人类复核助手的记录时保留助手为主体，取消「主体亲自操作」，另填人类执行人。只查阅就不授予写入和复核权。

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
