# 安装与校验 · 1.0.6.dev12

[返回门户](README.md) · [发布附件](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.6.dev12) · [升级和回退](UPGRADE.md)

## 先确认包的用途

| 文件 | 用途 |
| --- | --- |
| `lingshu-1.0.6.dev12-windows-x64.zip` | Windows x64 个人工作台，解压后从独立目录启动灵枢，先用练习资料 |
| `lingshu_memory-1.0.6.dev12-py3-none-any.whl` | Python 3.11+ 命令行、工作台、授权台。接入 MCP 需另装依赖 |
| `lingshu_memory-1.0.6.dev12.tar.gz` | Python 包源码。维护者和离线影子库迁入需使用完整工程克隆 |
| `build.json`、`SHA256SUMS.txt` | 构建环境、工程提交及上述文件的校验清单 |

工程提交为 [8bff18b1569c6d140838b8544bf329b94f2889e4](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/8bff18b1569c6d140838b8544bf329b94f2889e4)。门户的自动源码压缩包不能安装程序。安装包未签名，摘要只能核对下载内容。请从可信渠道核对发布者，遇到系统拦截先暂停。

在独立下载目录保存清单和所选附件。清单本身的 SHA-256 如下。

```text
7fe4b93e4918d7f93fe7dbb1975efe736f2b3a56757a7f0d0ca4211e41ed5251
```

PowerShell 示例核对便携包。选择其他附件时替换文件名。任何一步不一致都应停止。

```powershell
if ((Get-FileHash .\SHA256SUMS.txt -Algorithm SHA256).Hash -ne '7fe4b93e4918d7f93fe7dbb1975efe736f2b3a56757a7f0d0ca4211e41ed5251') { throw '清单不符' }
$name = 'lingshu-1.0.6.dev12-windows-x64.zip'
$actual = (Get-FileHash -LiteralPath $name -Algorithm SHA256).Hash
if ((Get-Content .\SHA256SUMS.txt) -notcontains "$actual  $name") { throw '附件不符' }
```

Linux 可用 `sha256sum SHA256SUMS.txt` 比较上方摘要，再用 `sha256sum --check --ignore-missing SHA256SUMS.txt` 确认所选附件列为 OK。

## 用 Python 体验个人工作台

在新目录运行。不要复用旧 npm 命令或旧环境。退出练习后，临时记录不保存。

```powershell
python -m venv .venv-lingshu12
$Py = ".\.venv-lingshu12\Scripts\python.exe"
& $Py -I -m pip install --no-index --no-deps .\lingshu_memory-1.0.6.dev12-py3-none-any.whl
& $Py -I -B -m lingshu --version
& $Py -I -B -m lingshu studio --open
```

Linux 下使用以下命令。

```bash
python3 -m venv .venv-lingshu12
py=.venv-lingshu12/bin/python
"$py" -I -m pip install --no-index --no-deps ./lingshu_memory-1.0.6.dev12-py3-none-any.whl
"$py" -I -B -m lingshu --version
"$py" -I -B -m lingshu studio --open
```

版本应显示 `lingshu-memory 1.0.6.dev12`。也可以用虚拟环境内的 `lingshu1` 运行，避免同名命令冲突。

## 接入宿主前，先在隔离环境自检

在上面的 PowerShell 环境安装可选依赖。此步骤需要可信软件源。已安装 DSH 的用户将示例路径替换为包含所需 Node 依赖的 DSH 安装根目录。

```powershell
& $Py -I -m pip install "mcp>=2.3,<3"
& $Py -I -B -m lingshu.dsh_bridge check --dsh-root "本机的 DSH 安装根目录"
```

应看到 `PASS`、`synthetic=true` 和 `activation=BLOCK`。这说明临时账户自检通过，日常连接未启用。请继续阅读[受管账户](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/8bff18b1569c6d140838b8544bf329b94f2889e4/docs/MANAGED_MEMORY.md)、[本机授权](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/8bff18b1569c6d140838b8544bf329b94f2889e4/docs/LOCAL_ACCESS.md)和[DSH 接入](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/8bff18b1569c6d140838b8544bf329b94f2889e4/docs/DSH_INSTALLED.md)。使用 Codex 访问个人账本请走[工作台只读入口](https://github.com/FuRongJun-1999/dsh-lingshu-memory/blob/8bff18b1569c6d140838b8544bf329b94f2889e4/docs/CODEX_STUDIO.md)。
