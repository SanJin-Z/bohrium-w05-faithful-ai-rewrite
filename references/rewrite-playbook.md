# 保真改写实操指南（中/英双语与研究状态锁）

## 1. 研究状态四分锁（绝不可混写）

| 原文状态 | 典型中/英文锚词 | 改写时必须守住的表达 | 致命错误示例（禁止） |
|---|---|---|---|
| **概念方案 / 拟验证** | 拟采用、计划、待冻结、待验证 / `proposed`, `planned`, `to be validated` | 明确标示“拟采用/计划于……阶段验证/验收阈值待定” | 改写成“已验证/实现了/demonstrated” |
| **构造示例** | 构造示例、示例对话 / `constructed example`, `illustrative excerpt` | 保留“作为构造示例/示意”定性，不作实证语料 | 改写成“实验观测表明/observed data show” |
| **参与者自述 vs 互动序列** | 自述、问卷反馈 vs 课堂互动转写 / `self-reported` vs `interactional sequence` | 严格区分主观自述与实际话语互动证据 | 把自述直接写成客观因果或课堂普遍行为 |
| **观察性/零模型比较** | 相比零模型、在……条件下 / `compared with null model`, `except for seed mass` | 保留比较基准、性状方向及特定例外 | 删掉例外或把相关改写成因果决定 |

## 2. 实质性去 AI 味儿重构技巧

- **压缩趋势重报**：同一变量在前后两句先给数值再空泛复述“这一显著上升趋势凸显了……”，合并为一句话直陈。
- **清除英文 AI 套话**：剔除 `delve into`, `pivotal role`, `underscores the importance of`, `serves as a testament`, `not only... but also`（无实质对比时）及句尾空泛 `-ing` 分词拔高（如 `, thereby paving the way for...`）。
- **清除中文 AI 套话**：剔除“值得注意的是”“深刻揭示了”“充分彰显了”“总而言之，这不仅……而且……”等无信息衔接，直接以主语和动词开句。
- **引文落点锁定**：若原句形式为 `Claim A (Author1, 2020), whereas Claim B (Author2, 2021).`，重组句式后 `(Author1, 2020)` 必须仍紧跟 `Claim A`，`(Author2, 2021)` 必须仍紧跟 `Claim B`。
