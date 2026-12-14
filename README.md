# W05｜保真改写：AI 特征如何改得更好（v2）

纯 Python 3 标准库 OOXML 目标段提取与保真改写审计 Skill：严格分离文首编辑委托表与正文目标段，锁定中英文语言、数值、括号/叙事引文与研究状态（方案/示例/自述 vs 已完成实证），交付可直接粘贴替换的去 AI 味儿重构稿与逐段保真核对表。

## 目录结构

- `SKILL.md`：Skill 主入口与实质去 AI 味儿保真改写流程
- `scripts/rewrite_guard.py`：纯标准库 OOXML 提取与分层保真审计工具（`extract`、`audit`、`finalize`、`fail`）
- `references/rewrite-playbook.md`：实质结构重构、研究状态锁与核对表规范
- `selftest/selftest.py`：动态生成含说明表与中英双语正文的合成 `.docx` 离线回归测试
- `SUBMISSION.md` / `GITHUB_URL.txt`：参赛说明与公开仓库索引
