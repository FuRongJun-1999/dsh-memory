# 安装与校验 · 1.0.6

[返回门户](README.md) · [发布附件](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.6) · [升级和回退](UPGRADE.md)

安装完成后，用[雨天见面的图解练习](FIRST_MEMORY.md)试一次保存、重开、改期和查回旧版。

## 先确认包的用途

[查看这次变化、测评条件与边界](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/RELEASE_NOTES_1.0.6.md) · [已有资料先在停写副本上升级](UPGRADE.md)

| 文件 | 用途 |
| --- | --- |
| `lingshu-1.0.6-windows-x64.zip` | Windows x64 个人工作台，解压后从独立目录启动灵枢，先用练习资料 |
| `lingshu_memory-1.0.6-py3-none-any.whl` | Python 3.11+ 命令行、工作台、授权台。接入 MCP 需另装依赖 |
| `lingshu_memory-1.0.6.tar.gz` | Python 包源码。维护者和离线影子库迁入需使用完整工程克隆 |
| `build.json`、`SHA256SUMS.txt` | 构建环境、工程提交及上述文件的校验清单 |

工程提交为 [198f41360990bdced69743f642f21a92891c2af7](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/198f41360990bdced69743f642f21a92891c2af7)。门户的自动源码压缩包不能安装程序。安装包未签名，摘要只能核对下载内容。请从可信渠道核对发布者，遇到系统拦截先暂停。

在独立下载目录保存清单和所选附件。清单本身的 SHA-256 如下。

```text
cb1562a67425df68daf05078fefb8e8d1ebd4bb1ac354af8b9e826dff0dc7286
```

PowerShell 示例核对便携包。选择其他附件时替换文件名。任何一步不一致都应停止。

```powershell
if ((Get-FileHash -LiteralPath .\SHA256SUMS.txt -Algorithm SHA256).Hash -ne 'cb1562a67425df68daf05078fefb8e8d1ebd4bb1ac354af8b9e826dff0dc7286') { throw '清单不符' }
$name = 'lingshu-1.0.6-windows-x64.zip'
$actual = (Get-FileHash -LiteralPath $name -Algorithm SHA256).Hash
if ((Get-Content -LiteralPath .\SHA256SUMS.txt) -notcontains "$actual  $name") { throw '附件不符' }
```

Linux 可用 `sha256sum SHA256SUMS.txt` 比较上方摘要，再用 `sha256sum --check --ignore-missing SHA256SUMS.txt` 确认所选附件列为 OK。

## 用 Python 体验个人工作台

在新目录运行。不要复用旧 npm 命令或旧环境。退出练习后，临时记录不保存。

```powershell
python -m venv .venv-lingshu106
$Py = ".\.venv-lingshu106\Scripts\python.exe"
& $Py -I -m pip install --no-index --no-deps .\lingshu_memory-1.0.6-py3-none-any.whl
& $Py -I -B -m lingshu --version
& $Py -I -B -m lingshu studio --open
```

Linux 下使用以下命令。

```bash
python3 -m venv .venv-lingshu106
py=.venv-lingshu106/bin/python
"$py" -I -m pip install --no-index --no-deps ./lingshu_memory-1.0.6-py3-none-any.whl
"$py" -I -B -m lingshu --version
"$py" -I -B -m lingshu studio --open
```

版本应显示 `lingshu-memory 1.0.6`。也可以用虚拟环境内的 `lingshu1` 运行，避免同名命令冲突。

## 让助手只读一项个人记忆

只要宿主能启动本机 MCP 标准输入输出进程，就可以按[个人库通用接入教程](MCP.md)准备启动参数。教程含 Claude Desktop、VS Code 和 Codex 配置示例。这条路径只需要上面的 Python 环境和可选依赖，无需 DSH、npm 或受管账户。

## 接入 DSH 前，先在隔离环境自检

在上面的 PowerShell 环境安装可选依赖。此步骤需要可信软件源。已安装 DSH 的用户将示例路径替换为包含所需 Node 依赖的 DSH 安装根目录。

```powershell
& $Py -I -m pip install ".\lingshu_memory-1.0.6-py3-none-any.whl[codex]"
& $Py -I -B -m lingshu.dsh_bridge check --dsh-root "本机的 DSH 安装根目录"
```

应看到 `PASS`、`synthetic=true`、`host=isolated` 和 `activation=BLOCK`。这说明临时账户自检通过，日常连接未启用。请继续阅读[受管账户](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/MANAGED_MEMORY.md)、[本机授权](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/LOCAL_ACCESS.md)和[DSH 接入](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/DSH_INSTALLED.md)。使用 Codex 访问个人账本请走[工作台只读入口](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/198f41360990bdced69743f642f21a92891c2af7/docs/CODEX_STUDIO.md)。

<a id="dsh-npm"></a>
## DSH 插件单独试用

[同名 npm 包 1.0.6](https://www.npmjs.com/package/@furongjun1999/dsh-memory/v/1.0.6) 使用 `next` 通道，首发时 `latest` 保留在 0.12.1。已有 0.12.x 用户请保留原版程序、配置和记忆库。**仅在新建的独立 npm 项目内执行。** 不要在现役 profile 原地升级。旧版命令、网页侧栏和配置不直接兼容。

```powershell
npm install --ignore-scripts --save-exact "@furongjun1999/dsh-memory@1.0.6"
node ./node_modules/@furongjun1999/dsh-memory/cli.mjs --version
```

本包随附上述同一份 Python wheel。安装时不会自动下载 Python 依赖、启用插件或迁移任何资料。先阅读包内 README，创建独立虚拟环境安装随附 wheel 的 `[codex]` 依赖，再运行 `dsh-memory check`。本轮使用 Windows x64、Python 3.12、Node 24.18 和 DSH 0.2.2-rc.5 验证。核对程序目录和 profile 解析的包确为同一版本。出现同名包冲突时保留原环境，改用干净的独立宿主。

连接须由持有人授权并在会话内明确审批。程序默认禁用。回退时先断开新会话，单独保留新增写入，使用原版程序与原资料目录。没有从新库向旧库自动反迁的承诺。

npm 压缩包 SHA-256 为 `7996634332646b22347318ab51e6dd3f5bc464d7298f8882a2e24933751f74ed`。它单独分发，不在 GitHub 五件附件清单里。
