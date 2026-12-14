# 保真改写实操指南（实质重构 + 研究状态锁）

## 1. 区分“表面换词”与“实质去 AI 味儿重构”

| 问题类型 | 低分做法（仅换词/浅删） | 高分做法（实质结构重构） |
|---|---|---|
| **模板化外壳** | 把“值得注意的是”换成“需要指出的是” | **直接删去空壳**，用具体研究主语和动词开句 |
| **趋势重报** | 两句话反复说“显著升高，体现了正向变化” | 合并为一句直陈变量方向、比较基准与例外 |
| **套式拔高尾巴** | 只把“具有重要里程碑意义”换成“具有重要意义” | 删去空泛评价，只保留材料明确支持的适用边界或机制联系 |
| **英文 AI 腔** | 把 `delve into` 换成 `explore into` | 剔除 `pivotal`, `underscores`, `serves as a testament`, `thereby -ing`，改用主动直白科研句法（`We tested...`, `These patterns indicate...`） |
| **机械编号/并列** | 保留呆板的 `(1)...(2)...` 与“不仅……而且……” | 仅在逻辑确需分条时保留；若属平行填充则重组为紧凑连贯句子 |

## 2. 研究状态四分锁（绝不可混写）

| 原文状态 | 典型中/英文锚词 | 改写时必须守住的表达 | 致命错误示例（禁止） |
|---|---|---|---|
| **概念方案 / 拟验证** | 拟采用、计划、待冻结、待验证 / `proposed`, `planned`, `to be validated` | 明确标示“拟采用/计划于……阶段验证/验收阈值待定” | 改写成“已验证/实现了/demonstrated” |
| **构造示例** | 构造示例、示例对话 / `constructed example`, `illustrative excerpt` | 保留“作为构造示例/示意”定性，不作实证语料 | 改写成“实验观测表明/observed data show” |
| **参与者自述 vs 互动序列** | 自述、问卷反馈 vs 课堂互动转写 / `self-reported` vs `interactional sequence` | 严格区分主观自述与实际话语互动证据 | 把自述直接写成客观因果或课堂普遍行为 |
| **观察性/零模型比较** | 相比零模型、在……条件下 / `compared with null model`, `except for seed mass` | 保留比较基准、性状方向及特定例外 | 删掉例外或把相关改写成因果决定 |

## 3. 引文落点与 `fidelity_checklist` 规范

- 若原句为 `Claim A (Smith & Lee, 2020; Wang, 2021).` 或拆句成两句，引文必须仍紧跟原对应主张。
- 推荐每段 `fidelity_checklist` 字段：
  ```json
  {
    "research_status_and_objects": "保留拟验证状态与测试对象，未升级为已开展实证",
    "data_and_comparators": "保留95%目标与零模型比较方向",
    "citations_and_attribution": "(Zhang et al., 2024) 归属原命题无偏移",
    "premises_and_negations": "保留前提与例外条件",
    "ai_issues_resolved": "删除套话外壳与趋势重报，结构重构更简洁",
    "review_flags": [],
    "notes": "..."
  }
  ```
