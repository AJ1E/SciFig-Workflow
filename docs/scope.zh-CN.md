# 发布范围

[首页](../README.zh-CN.md) · [English](scope.md)

| 组成 | 来源及许可 | 入口与证据 | 限制 |
| --- | --- | --- | --- |
| 通用工作流 | 原创 Python 代码，MIT | [命令行](../src/scifig_workflow/cli.py) · [测试](../tests) | 18 种通用实证图型、6 类矢量示意图、三线表、`plan`/`select`/`science-audit`/`placement`/`candidates`/`blind-review`/`run`、`scifig-sync`、本地文件 |
| 完整案例 | 原创确定性模拟和示意图，MIT | [图库](gallery.zh-CN.md) · [独立复算](../tests/test_recompute.py) | 仅用于演示。4 组直接受控重绘，外部 MIT 对照边界见[验证说明](validation.zh-CN.md) |
| Classic | 统一维护的 MIT 许可 SciFig Classic 4.0.0 及学术文档引擎 | [安装与检查](../classic/README.zh-CN.md) | 48 套模板、11 个主题、9 份通用文档 Profile、32 个 SVG 图元、CeTZ 与 LaTeX 冒烟源及 Word/LaTeX `placement-verify`；私人档案存放在 Git 之外 |
| 技能 | 23 个统一技能（15 绘图 + 8 学术文档），MIT | [索引](../skills/README.zh-CN.md) · [示例核查](../skills/verify.py) | 客户端发现方式各异，正文英文，摘要双语 |
| 字体和依赖 | [第三方说明](../THIRD_PARTY_NOTICES.md) | 图库文件嵌入 DejaVu 子集 | 未捆绑专有字体安装包或外部绘图库 |

主 wheel 包含 Python 源码、CSV、主题、投稿检查配置和案例生成器。获取预生成图库、技能和 Classic 源码请下载仓库。主包导入名为 `scifig_workflow`，请将 Classic 的 `scifig` 命名空间与无关发行包隔离。

[公开的导航项目](https://github.com/AJ1E/Adaptive-Kalman-Filtering/tree/0f2d1cf4692f18e8219a7dc2762a179b6e784815)有绘图脚本，但在该脚本中未发现直接调用 SciFig 的证据。本项目的[导航图](cases/kalman.zh-CN.md)使用全新模拟。公开包不含历史研究结果、机构模板、不可再分发的资产、本机设置或服务凭据。通用检查不依赖 Word 自动化，也不能保证满足所有出版要求。
