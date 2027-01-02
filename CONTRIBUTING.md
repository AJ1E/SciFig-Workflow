# Contributing · 参与贡献

Use a fresh Python 3.11+ environment. Run from the repository root.

请在全新的 Python 3.11 或更高版本环境中，从仓库根目录运行。

```sh
python -m pip install ".[test]" build ruff twine
python -m ruff check src tests
python -m pytest
python tools/catalog.py --check
python skills/verify.py
python -m build
python -m twine check --strict dist/*
```

On Windows, if `%TEMP%` permissions block pytest temporary directories, pass a local short path such as `python -m pytest --basetemp=.pytest_tmp` and remove it after the run.

在 Windows 上，如果 `%TEMP%` 权限导致 pytest 临时目录创建失败，可传入仓库内短路径（例如 `python -m pytest --basetemp=.pytest_tmp`），测试完成后清理即可。

For a new figure include a question, a deterministic generator, an independent numerical assertion, a failure case and both language pages. Update the case catalog and rebuild the example. Check at final width, with color removed, and on a small screen. Explain changed outputs and cite any borrowed material with its license. Keep pull requests focused. Never send access tokens, raw participant data, unpublished work or private paths. Use tiny synthetic reproductions in issues.

新增图例需说明问题、确定性数据生成方法、独立数值断言、失败样例，并补齐中英文页面。请更新索引并重建对应案例，按成品宽度、灰度和小屏幕检查。说明变化，注明复用内容及其许可。每次提交聚焦一个问题。请勿提交访问凭据、参与者原始数据、未发表作品或私人路径，反馈时请用最小合成示例。
