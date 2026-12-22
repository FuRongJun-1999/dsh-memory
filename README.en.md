# Lingshu Memory · Official portal

[中文](README.md) · [1.0.6.dev12 prerelease](https://github.com/FuRongJun-1999/dsh-memory/releases/tag/v1.0.6.dev12) · [Engineering source](https://github.com/FuRongJun-1999/dsh-lingshu-memory/tree/8bff18b1569c6d140838b8544bf329b94f2889e4) · [Report a problem](https://github.com/FuRongJun-1999/dsh-memory/issues)

Start with the Windows x64 portable ZIP in an empty directory or install the Python wheel in a new Python 3.11+ virtual environment. Verify [the manifest and your download](INSTALL.md) before running. The automatic GitHub source archives contain only portal files.

```bash
python -m pip install --no-index --no-deps ./lingshu_memory-1.0.6.dev12-py3-none-any.whl
python -I -B -m lingshu --version
python -I -B -m lingshu studio --open
```

This unsigned local preview stores plaintext. Use the practice workspace first. Do not point it at an existing database. DSH needs separate dependencies, grants and host approval. Installation does not activate DSH or migrate existing files.

[0.12 source](https://github.com/FuRongJun-1999/dsh-memory/tree/legacy/0.12) and historical downloads remain available. Keep a verified backup, test on a separate copy and preserve post-cutover changes before rollback. See the [upgrade guide](UPGRADE.md). No npm update accompanies this prerelease.

Send code contributions to [the engineering repository](https://github.com/FuRongJun-1999/dsh-lingshu-memory). Never post message content, personal data, tokens or private logs.
