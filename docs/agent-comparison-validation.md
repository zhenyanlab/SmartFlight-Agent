# 三方提示词与循环文档验收记录

- 日期：2026-12-08（Asia/Singapore）。
- 交付：`agent-prompts-and-loop-comparison.html`。
- 生成：`travel-supplier-service/.venv/Scripts/python.exe SmartFlight-Agent/docs/build_agent_comparison_doc.py`（从工作区根目录执行）。
- HTTP：`http://127.0.0.1:8022/assets/agent-prompts-and-loop-comparison.html` 返回 200，内容逐字节等于 docs 下文件。
- 文件：51,678 字节；SHA256 `415bcce86bcf45f7d87344055cf7d173f6578b2e235fb53c6a14ea4217aef84b`。
- 静态检查：8 个目录锚点均有目标，无重复 ID；13 个源码折叠区、1 张内嵌 SVG；无外部脚本、样式或图片依赖；无未替换占位符。
- Chrome 实际检查：标题、版本表、提示词架构图和模型目录表显示正常；目录跳转到提示词、源码证据；Codex 继续状态的源码通过键盘展开，确认显示 `needs_follow_up` 条件与源码行号。
- 交互观察：从平滑目录跳转后紧接点击源码标题，第一次未展开；检查当前状态后通过 Enter 成功展开。未据第一次点击宣称通过。
- `git diff --check` 无错误（新增未跟踪文件的内容另由生成及 HTML 检查验证）。
- 未覆盖：移动设备、其他浏览器、外网源码链接可达性。本次没有运行真实模型、64 条业务评测或修改运行代码；文档中的后续验收方案均为待执行。
- 版本限制：Codex 分析使用本地源码提交 cf3c50ff40c12d479c23adcc8b6210b70cd5f036；已安装 CLI 0.174.0，未证明二者逐行一致。DSH 使用已安装包 0.2.2-rc.5 源码。
