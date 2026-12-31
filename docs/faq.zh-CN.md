# 常见问题

[首页](../README.zh-CN.md) · [安装](install.zh-CN.md) · [教程](tutorial.zh-CN.md) · [English](faq.md)

## 为什么找不到命令，或版本号不对？

先激活[安装](install.zh-CN.md)时使用的环境，再核对实际调用的 Python 和包。

```sh
python -I -c "import sys, scifig_workflow as s; print(sys.executable, s.__version__, s.__file__)"
python -m pip show scifig-workflow
python -m scifig_workflow plot --help
```

第一条命令使用隔离模式，忽略当前目录、用户级安装目录和 Python 环境变量。如果隔离模式能用而普通导入失败，请检查当前目录下是否有 `scifig_workflow.py` 文件或 `scifig_workflow` 目录。如果两种方式都失败，用 `python -c "import sys; print(sys.executable)"` 确认解释器，再在该环境的项目根目录执行 `python -m pip install .`。即使命令行入口不在 PATH 中，也可以用最后一条命令的模块调用方式。公开诊断信息前请隐去本机路径。

## 为什么 CSV 无法读取或绘制？

- 导出为逗号分隔的 UTF-8 CSV。首行每列都要有名称且不能重复，支持 UTF-8 BOM。含逗号的字段要用双引号括起来，每行字段数保持一致。
- 核对列名的大小写和空格。用英文句点作为小数点，填写有限数值。普通折线图需要留缺口时，将 y 留空。填写 `NA` 会触发数值校验错误。
- 检查每组折线的 x 是否重复或倒序。重复观测可用散点图。使用 `--log-y` 时，实际观测值 y 和上下限都必须大于零。零值有实际意义时，请用线性轴保留它们。
- [图廊](gallery.zh-CN.md)中的每个案例都有规定的列名，部分案例还要求特定的实验设计。请对照生成的 `data.csv` 和案例页说明准备数据。如需自定义列名，可用 `plot`。

## 中文显示为方框或提示缺字怎么办？

默认的 DejaVu Sans 字体覆盖的文字有限。可先列出 Matplotlib 能识别的字体。

```sh
python -c "from matplotlib import font_manager as fm; print(sorted(fm.get_font_names()))"
```

选择能覆盖全部标签的已安装字体。新装字体后请重启 Python。例如，若列表中有 Microsoft YaHei，可将[电压示例](tutorial.zh-CN.md)的坐标轴标签参数替换为 `--font "Microsoft YaHei" --xlabel "时间 (s)" --ylabel "电压 (mV)"`。在 Python 中调用 `plot` 时可传入 `font="Microsoft YaHei"`。请同时核对负号和单位。交付 SVG 时，如果更看重字形一致且无需继续编辑文字，可用 `outlined.svg`。

## 印刷字号太小，提高 DPI 有用吗？

在相同物理尺寸下，提高 DPI 会增加像素数。请在绘图时指定实际栏宽，并用 `check` 按论文中的排版宽度检查。原本 10 磅的标签，宽度缩至一半后只剩 5 磅。检查最终文档中的文字是否拥挤、清晰，数值是否正确。详见[图片检查](checks.zh-CN.md)和[期刊指南](journals.zh-CN.md)。

## 为什么有检查提示，命令仍然成功？

绘图或检查完成后，退出码 `0` 允许存在警告和人工复核项。退出码 `1` 表示至少发现一项严重程度为 `error` 的问题。参数错误和程序已处理的输入错误返回 `2`。请分别查看 `check` 输出的 JSON 和 `manifest.json` 中的图对象检查结果。命令成功无法证明统计分析正确。

## 哪些文件要保存？分享时注意什么？

请一起保存原始 CSV、代码版本、清单、实际运行的命令和字体信息。清单记录的是输入文件字节的哈希值，仅改变换行符也可能改变哈希值。复现命令中的 `MY.csv` 等占位符需要替换为实际路径，并另选输出目录。字体和依赖版本的变化可能影响绘制结果。

程序不会将用户提供的 CSV 复制到输出目录，但清单中可能含有列名、标题、轴标签和诊断文字。分享前请逐个检查文件，包括缩略图和 SVG 中可编辑的文字。图廊默认写出合成数据。如果案例目录已有 `data.csv`，使用自备表时需要另选输出目录。

从 0.2 版开始，`plot`、`gallery`、`check` 的 `--strict` 模式也会在出现警告时返回 1，人工复核项仍需单独判断。`verify` 发现输入、导出、源码或版本不一致时返回 1。详见[使用教程](tutorial.zh-CN.md)。
