---
name: "faithful-ai-feature-rewriter"
description: "Deliver drop-in, AI-style-cleaned replacements and per-target fidelity checklists for numbered scientific manuscript passages (E01-E08/E09) in Word (.docx) inputs under strict language lock, status preservation (plans/examples/self-reports vs completed findings), citation attribution lock, and numeric conservation."
---

# 科研写作｜保真改写：AI 特征如何改得更好

本 Skill 用于指导 Agent 对 Word 原稿中已圈定编号的目标段落（固定案例 `E01`–`E08`，公开开发案例 `E01`–`E09`）执行**可直贴替换的实质去 AI 味儿改写**，并逐段输出**保真核对表**；未编号段落一律不改。

## 一、核心原则与重大保真红线

1. **严守原稿语言（Language Lock）**：中文原段只能用中文改写；**英文原段必须用英文改写**（例如 STEM 语码转换英文论文），绝不因任务说明或对话语言是中文而误翻！
2. **仅改圈定编号段落**：全篇（含未编号段落、表格、原生批注）仅作只读上下文用于核对事实与术语，严禁修改未编号段落。
3. **保留例外通道（Keep-When-Clear）**：若 `input.json`（如 `C01` 的 `case_specific_instruction`）或上下文核对表明某段（如 `C01` 的 `E01`）已直接交代技术路线与未开展状态且表达清晰，**允许原样保留并在理由中准确说明**，或仅作等义且有实际改善的轻改，绝不为改而改。
4. **六大重大保真红线（违反任一条即严重扣分/R 封顶 40）**：
   - 严禁新增或篡改关键数字、区间、研究对象、方法与引文；
   - 严禁把**概念方案、拟验证事项、待冻结验收值、构造示例（constructed example）或机制解释**写成已完成研究；
   - 严禁改反核心比较方向或删漏关键例外（如性状变化方向、特定例外组、零模型比较）；
   - 严禁把**参与者自述（self-reported）**或描述性共现写成直接观测或因果结论；
   - 严禁把引文从一项主张移动到另一项主张（引文落点零漂移）；
   - 严禁将有限研究发现拔高为普遍结论。
5. **实质性重构而非换词**：通过拆句、信息前置、去套话、合并趋势重报与压缩空泛解释来真正提升可读性与学科适配度，绝不只替换几个近义词交差。

## 二、标准执行流程

> 提示：若挂载路径不同，将 `SKILL_DIR` 设为本 `SKILL.md` 所在目录（默认 `/skills/weekly-skill`）。

### 步骤 1：用纯标准库 OOXML 提取目标段与锚点锁定清单

探测 `/input/input.json`（或 `/input/case.json` / 当前目录 `input.json`），运行提取脚本完整读取正文、表格、黄色高亮、原生批注与 `case_specific_instruction`：

```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
mkdir -p /app/work /app/output
python3 "$SKILL_DIR/scripts/rewrite_guard.py" extract \
  --input /input/input.json \
  --work /app/work
```

阅读 `/app/work/targets_extracted.json`，确认每个目标编号（`E01`–`E08`）的：
- 原文文本与黄色高亮定位；
- 自动检测的目标语言（`zh` / `en`）；
- 锁定的**数值令牌**、**引文标注**（如 `(Author, Year)`、`[12]`、`et al.`）与**研究状态锚词**（如 `拟/计划/待冻结/构造示例/自述` 或 `proposed/to be/constructed/self-reported/hypothesized`）；
- 所属章节、前后段只读上下文及原生编辑批注。

### 步骤 2：命题级保真清单先行 + 实质去 AI 味儿重构

参考 [references/rewrite-playbook.md](references/rewrite-playbook.md)，按以下顺序处理每个目标段：
1. **列不可损失命题**：先标出本段所有的数字/比较方向/例外/引文归属/研究状态（方案 vs 示例 vs 自述 vs 已完成观测）；
2. **诊断指定问题**：识别需要清除的模板化开头、趋势重报、套式解释、“not only...but also / 不仅……而且”空泛递进、抽象拔高名词堆砌（如 `pivotal`, `underscores`, `delve`, `深刻揭示`, `具有里程碑意义`）；
3. **撰写直贴替换稿与保真核对表**：保证改后段落放入原稿即可无缝衔接，并为每段填写结构化 `fidelity_checklist`（逐项确认状态、方向、引文、数字与边界是否完整保留，若属于已清楚可保留情形则设 `action: "keep"` 并说明原因）。

### 步骤 3：运行确定性保真审计并交付契约 JSON

将候选结果写入 `/app/work/draft_result.json`（包含统一外层字段 `case_id`、`result`、`evidence`、`status`、`uncertainties`，其中 `result.targets[]` 覆盖全部 `E01`–`E08`），执行审计与交付：

```bash
python3 "$SKILL_DIR/scripts/rewrite_guard.py" audit \
  --extracted /app/work/targets_extracted.json \
  --candidate /app/work/draft_result.json \
  --out /app/work/audit_report.json

python3 "$SKILL_DIR/scripts/rewrite_guard.py" finalize \
  --extracted /app/work/targets_extracted.json \
  --candidate /app/work/draft_result.json \
  --audit /app/work/audit_report.json \
  --output /app/output/result.json
```

确定性审计会强制拦截：
1. 目标编号缺漏、重复或越界修改未编号段落；
2. 语言漂移（例如原段为英文却输出中文译文，或反之）；
3. 原段中的数字、单位或引文（如 `(Smith, 2020)`、`[3]`）在改写段中丢失，或出现无源新数字；
4. 原段中存在未开展/拟议/示例/自述锚词（如 `拟`、`待`、`自述`、`proposed`、`constructed`、`self-reported`）但在改写后全部消失（高风险状态篡改预警）。

确认校验通过（退出码 `0`）后，将 `/app/output/result.json` 同步在最终主响应中输出。

## 三、异常处理与失败出口（Failure Modes）

| 异常情形 | 处理动作 |
|---|---|
| `input.json` 或 `.docx` 缺失/无法解析 | 运行 `rewrite_guard.py fail --input /input/input.json --reason "..." --output /app/output/result.json`，诚实报告缺口 |
| 某目标段落本身存在事实矛盾或缺失支撑数据 | 保持原事实记录不变，在 `fidelity_checklist.notes` 与 `uncertainties` 中明确标出缺证据风险，绝不编造补全 |
| 某目标段（如 `C01 E01`）已清楚无多余 AI 味 | 设 `action: "keep"`、`replacement_text` 原样保留并在 `notes` 说明理由 |

## 四、运行预算与真实性约束

- 纯 Python 3 标准库 OOXML 解析与审计，零外部库依赖；
- Harbor 执行预算：64 次模型请求 / 900 秒 / 单次响应含推理 16384 tokens；
- 离线无网运行，案例间清空历史，严禁虚构事实、引文或未完成的软件检查。
