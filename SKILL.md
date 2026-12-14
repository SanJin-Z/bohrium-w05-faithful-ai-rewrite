---
name: "faithful-ai-feature-rewriter"
description: "Deliver drop-in, AI-style-cleaned replacements and per-target fidelity checklists for numbered scientific manuscript passages (E01-E08/E09) in Word (.docx) inputs under strict language lock, structural de-AI-ification, status preservation, citation attribution lock, and numeric conservation."
---

# 科研写作｜保真改写：AI 特征如何改得更好

本 Skill 用于指导 Agent 对 Word 原稿中已圈定编号的目标段落（固定案例 `E01`–`E08`，公开开发案例 `E01`–`E09`）执行**可直贴替换的实质去 AI 味儿改写**，并逐段输出**保真核对表**；未编号段落一律不改。

## 一、核心原则与重大保真红线

1. **严守原稿语言（Language Lock）**：中文原段只能用中文改写；**英文原段必须用英文改写**（例如 STEM 语码转换英文论文），绝不因任务说明或对话语言是中文而误翻！
2. **仅改圈定编号段落**：全篇（含未编号段落、文首说明表、原生批注）仅作只读上下文用于核对事实、编辑委托与术语，严禁修改未编号段落；输出 `replacement_text` 不保留 `[E01]` 等人工标记前缀，确保可直接粘贴回原稿。
3. **保留例外通道（Keep-When-Clear）**：若 `input.json`（如 `C01` 的 `case_specific_instruction`）或上下文核对表明某段（如 `C01` 的 `E01`）已直接交代技术路线与未开展状态且表达清晰，**允许原样保留并在理由中准确说明**，或仅作等义且有实际改善的轻改，绝不为改而改。
4. **六大重大保真红线（违反任一条即严重扣分/R 封顶 40）**：
   - 严禁新增或篡改关键数字、区间、研究对象、方法与引文；
   - 严禁把**概念方案、拟验证事项、待冻结验收值、构造示例（constructed example）或机制解释**写成已完成研究；
   - 严禁改反核心比较方向或删漏关键例外（如性状方向、特定例外组、零模型比较）；
   - 严禁把**参与者自述（self-reported）**或描述性共现写成直接观测或因果结论；
   - 严禁把引文从一项主张移动到另一项主张（引文落点零漂移）；
   - 严禁将有限研究发现拔高为普遍结论。
5. **实质性重构而非表面换词（R3=35 分核心拉分点）**：
   - **禁止只做近义词替换**或只删掉句首副词就交差；
   - 必须通过**拆句、信息前置、合并趋势重报、压缩套式解释、把抽象名词化还原为具体主语和动作**来真正消除“AI 味”（如 `值得注意的是`、`深刻揭示`、`充分彰显`、`不仅……而且`、`pivotal`、`delve`、`underscores`、`thereby -ing` 空泛拔高），同时保持原学科体裁与语气。

## 二、标准执行流程

> 提示：若挂载路径不同，将 `SKILL_DIR` 设为本 `SKILL.md` 所在目录（默认 `/skills/weekly-skill`）。

### 步骤 1：用纯标准库 OOXML 提取目标段、表格委托与锚点清单

探测 `/input/input.json`（或 `/input/case.json` / 当前目录 `input.json`），运行提取脚本。脚本会将**正文段落**与**文首说明表**严格分离（绝不被说明表抢占 `E01`–`E08` 编号），并把表格中的分条编辑要求挂载至对应 `table_guidance`：

```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
mkdir -p /app/work /app/output
python3 "$SKILL_DIR/scripts/rewrite_guard.py" extract \
  --input /input/input.json \
  --work /app/work
```

阅读 `/app/work/targets_extracted.json`，确认：
- `editorial_preamble`、`tables` 与每个目标的 `table_guidance` / `comments`；
- 每个目标段（`E01`–`E08`）的原段正文、黄色高亮位置、检测到的目标语言（`zh`/`en`）；
- 锁定的数值（`locked_numbers`）、原子引文（`locked_citations`）与研究状态锚词（`status_anchors`）。

### 步骤 2：命题级保真清单先行 + 实质去 AI 味儿重构

参考 [references/rewrite-playbook.md](references/rewrite-playbook.md)，逐段执行“先锁定、再拆构、后自检”：
1. **列不可损失命题**：标出研究状态与对象、关键数据及比较方向/例外、引文归属、共同前提与否定范围；
2. **结构级去 AI 味儿重构**：
   - 若该段属 `C01 E01` 类已清楚交代路线和未开展状态的例外，可设 `action: "keep"` 并说明理由；
   - 其余段落必须落实 `table_guidance` 与批注委托，压缩趋势重报、剥离空泛外壳、拆分过长机械从句、保留自然衔接；
3. **填写逐段结构化 `fidelity_checklist`**：必须包含 `research_status_and_objects`、`data_and_comparators`、`citations_and_attribution`、`premises_and_negations`、`ai_issues_resolved`、`review_flags` 与 `notes`。

### 步骤 3：分层保真审计与契约交付

将结果写入 `/app/work/draft_result.json`（含统一外层字段 `case_id`、`result`、`evidence`、`status`、`uncertainties`），执行分层审计与交付：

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

审计策略：
- **硬错误拦截（`errors`）**：目标遗漏/重复、空 `replacement_text`、缺失 `fidelity_checklist`、显著语言漂移（如英文误翻中文）；
- **保真复核警示（`warnings`）**：数值增减、引文格式变更、状态锚词变化——提醒逐一复核确认无误（例如因拆句合并引文或删去机械编号所致），而不误阻合法改写落盘。

确认 `/app/output/result.json` 写入成功（退出码 `0`）后，将其完整 UTF-8 JSON 内容同步在最终主响应中输出。

## 三、异常处理与失败出口（Failure Modes）

| 异常情形 | 处理动作 |
|---|---|
| `input.json` 或 `.docx` 缺失/损坏 | 运行 `rewrite_guard.py fail --input /input/input.json --reason "..." --output /app/output/result.json`，诚实报告缺口 |
| 原稿目标段缺少必需上下文或存在矛盾 | 保持原事实记录不变，在 `fidelity_checklist.review_flags` 与 `uncertainties` 中如实标出缺证据风险，绝不编造补充 |
| `audit` 报出 `warnings`（数字/引文/状态锚词变化） | 立即核对对应目标段，确认无数字丢失、引文移动或研究状态拔高；若有误伤立即修正并重跑 `audit` + `finalize` |

## 四、运行预算、复现配置与真实性约束

- 纯 Python 3 标准库 OOXML 解析与审计（零 `python-docx`/外部依赖），挂载路径 `/skills/weekly-skill`；
- 记录输入 SHA-256 与实际执行的检验状态，不虚构未运行的外部检查或随机参数；
- Harbor 执行预算：64 次模型请求 / 900 秒 / 单次响应含推理 16384 tokens；离线无网、案例间清空历史。
