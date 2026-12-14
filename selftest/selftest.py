#!/usr/bin/env python3
"""Offline self-test suite for w05-faithful-ai-rewrite v2 (TemporaryDirectory only).
Tests body-vs-table separation, CJK-adjacent target IDs, split/narrative citations,
mechanical list numbering removal, keep-when-clear exception, and language-drift blocking."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

SKILL_ROOT = Path(__file__).resolve().parent.parent
TOOL = SKILL_ROOT / "scripts" / "rewrite_guard.py"

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-package.wordprocessingml.comments+xml"/>
</Types>"""

RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>
</Relationships>"""


def write_docx_with_table(
    path: Path,
    table_rows: list[list[str]],
    paragraphs: list[tuple[str, bool, str]],
    comment_text: str,
) -> None:
    tbl_xml = ""
    if table_rows:
        trs = []
        for row in table_rows:
            tcs = "".join(f"<w:tc><w:p><w:r><w:t>{escape(cell)}</w:t></w:r></w:p></w:tc>" for cell in row)
            trs.append(f"<w:tr>{tcs}</w:tr>")
        tbl_xml = f"<w:tbl>{''.join(trs)}</w:tbl>"

    p_xml = []
    for text, hl, cid in paragraphs:
        hl_tag = "<w:rPr><w:highlight w:val=\"yellow\"/></w:rPr>" if hl else ""
        if cid:
            p_xml.append(
                f"<w:p><w:commentRangeStart w:id=\"{cid}\"/><w:r>{hl_tag}<w:t>{escape(text)}</w:t></w:r>"
                f"<w:commentRangeEnd w:id=\"{cid}\"/><w:r><w:commentReference w:id=\"{cid}\"/></w:r></w:p>"
            )
        else:
            p_xml.append(f"<w:p><w:r>{hl_tag}<w:t>{escape(text)}</w:t></w:r></w:p>")
    doc_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{tbl_xml}{''.join(p_xml)}</w:body></w:document>"""
    comments_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:comment w:id="1" w:author="Editor"><w:p><w:r><w:t>{escape(comment_text)}</w:t></w:r></w:p></w:comment>
</w:comments>"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("_rels/.rels", RELS)
        zf.writestr("word/_rels/document.xml.rels", DOC_RELS)
        zf.writestr("word/document.xml", doc_xml)
        zf.writestr("word/comments.xml", comments_xml)


def run_tool(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(TOOL), *args], text=True, capture_output=True)


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_w5_v2_comprehensive() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # Suite 1: Chinese manuscript with Chinese instruction table + CJK-adjacent IDs ("第E01段") + keep exception
        c1 = root / "C01"
        write_docx_with_table(
            c1 / "materials" / "C01_SYN.docx",
            table_rows=[
                ["编号", "编辑委托"],
                ["E01", "若原句清楚可直接保留"],
                ["E02", "删除套话拔高，保留95%与（Zhang et al., 2024）以及拟验证状态"],
            ],
            paragraphs=[
                ("未编号背景段：本段落不在修改范围内。", False, ""),
                ("第E01段 本方案拟在30米测试台架开展声学检测，具体验收阈值尚待后续标定。", True, "1"),
                ("第E02段 值得注意的是，(1) 这一概念方案深刻彰显了高达95%检出潜力的里程碑意义（Zhang et al., 2024），(2) 其拟验证精度仍待冻结。", True, ""),
            ],
            comment_text="E01 可保留；E02 去编号与套话。",
        )
        write_json(
            c1 / "input.json",
            {
                "case_id": "C01_SYN",
                "material": {"path": "materials/C01_SYN.docx", "format": "docx"},
                "case_specific_instruction": "E01 若原句已清楚，可保留并说明理由",
            },
        )
        w1 = root / "work1"
        assert run_tool("extract", "--input", str(c1 / "input.json"), "--work", str(w1)).returncode == 0
        ext1 = json.loads((w1 / "targets_extracted.json").read_text(encoding="utf-8"))
        assert ext1["expected_target_ids"] == ["E01", "E02"], ext1["expected_target_ids"]
        assert len(ext1["targets"][1]["table_guidance"]) == 1
        assert "(Zhang et al., 2024)" in ext1["targets"][1]["locked_citations"]
        # Mechanical list markers (1) and (2) must NOT pollute locked_numbers
        assert "1" not in ext1["targets"][1]["locked_numbers"] and "2" not in ext1["targets"][1]["locked_numbers"]

        cand1 = {
            "case_id": "C01_SYN",
            "result": {
                "targets": [
                    {
                        "target_id": "E01",
                        "action": "keep",
                        "replacement_text": "本方案拟在30米测试台架开展声学检测，具体验收阈值尚待后续标定。",
                        "fidelity_checklist": {
                            "research_status_and_objects": "保留拟开展与待定阈值状态",
                            "data_and_comparators": "保留30米台架",
                            "citations_and_attribution": "无引文",
                            "premises_and_negations": "保留条件",
                            "ai_issues_resolved": "原句已清晰，按例外保留",
                            "review_flags": [],
                            "notes": "keep exception",
                        },
                    },
                    {
                        "target_id": "E02",
                        "action": "rewrite",
                        "replacement_text": "该概念方案预计可支持95%的检出目标（Zhang et al., 2024），其具体拟验证精度阈值尚待后续测试冻结。",
                        "fidelity_checklist": {
                            "research_status_and_objects": "保留概念方案与拟验证/待冻结状态",
                            "data_and_comparators": "保留95%",
                            "citations_and_attribution": "保留(Zhang et al., 2024)",
                            "premises_and_negations": "无偏移",
                            "ai_issues_resolved": "去除机械编号(1)(2)与套话拔高",
                            "review_flags": [],
                            "notes": "rewritten cleanly",
                        },
                    },
                ]
            },
            "evidence": [{"location": "C01_SYN.docx", "note": "仅修改E02，E01原样保留"}],
            "status": {"code": "success", "reason": ""},
            "uncertainties": [],
        }
        write_json(w1 / "cand.json", cand1)
        aud1 = run_tool("audit", "--extracted", str(w1 / "targets_extracted.json"), "--candidate", str(w1 / "cand.json"), "--out", str(w1 / "audit.json"))
        assert aud1.returncode == 0, aud1.stdout
        assert json.loads((w1 / "audit.json").read_text(encoding="utf-8"))["warnings"] == []
        assert run_tool("finalize", "--extracted", str(w1 / "targets_extracted.json"), "--candidate", str(w1 / "cand.json"), "--audit", str(w1 / "audit.json"), "--output", str(root / "out1.json")).returncode == 0

        # Suite 2: Chinese top instruction table referencing E01 + English body target!
        # Must NOT let Chinese table steal E01 and misclassify language as 'zh'!
        c3 = root / "C03"
        write_docx_with_table(
            c3 / "materials" / "C03_SYN.docx",
            table_rows=[
                ["目标编号", "中文编辑说明"],
                ["E01", "用英文压缩套话并拆句，保留12名学生自述与构造示例及两条引文"],
            ],
            paragraphs=[
                ("[E01] Notably, it is pivotal to delve into how 12 students' self-reported code-switching patterns function in this constructed example (Smith & Lee, 2020; Wang, 2021).", True, "1"),
            ],
            comment_text="Keep English; do not turn constructed example into empirical observation.",
        )
        write_json(c3 / "input.json", {"case_id": "C03_SYN", "material": {"path": "materials/C03_SYN.docx", "format": "docx"}})
        w3 = root / "work3"
        assert run_tool("extract", "--input", str(c3 / "input.json"), "--work", str(w3)).returncode == 0
        ext3 = json.loads((w3 / "targets_extracted.json").read_text(encoding="utf-8"))
        assert ext3["targets"][0]["language"] == "en", "Chinese instruction table must not hijack English target language!"
        assert "(Smith & Lee, 2020)" in ext3["targets"][0]["locked_citations"]
        assert "(Wang, 2021)" in ext3["targets"][0]["locked_citations"]

        # Split citation across two sentences + narrative citation style -> must pass with zero warnings!
        good_en = {
            "case_id": "C03_SYN",
            "result": {
                "targets": [
                    {
                        "target_id": "E01",
                        "action": "rewrite",
                        "replacement_text": (
                            "This constructed example illustrates 12 students' self-reported code-switching practices "
                            "(Smith & Lee, 2020). Wang (2021) outlines the same interactional framing."
                        ),
                        "fidelity_checklist": {
                            "research_status_and_objects": "Kept constructed example and self-reported status",
                            "data_and_comparators": "Kept 12 students",
                            "citations_and_attribution": "Kept both citations on respective claims",
                            "premises_and_negations": "Preserved",
                            "ai_issues_resolved": "Removed 'Notably, it is pivotal to delve into'",
                            "review_flags": [],
                            "notes": "Split into two clean English sentences",
                        },
                    }
                ]
            },
            "evidence": [{"location": "C03_SYN.docx", "note": "English language lock verified"}],
            "status": {"code": "success", "reason": ""},
            "uncertainties": [],
        }
        write_json(w3 / "good_en.json", good_en)
        aud3 = run_tool("audit", "--extracted", str(w3 / "targets_extracted.json"), "--candidate", str(w3 / "good_en.json"), "--out", str(w3 / "audit3.json"))
        assert aud3.returncode == 0, aud3.stdout
        assert json.loads((w3 / "audit3.json").read_text(encoding="utf-8"))["warnings"] == []
        assert run_tool("finalize", "--extracted", str(w3 / "targets_extracted.json"), "--candidate", str(w3 / "good_en.json"), "--audit", str(w3 / "audit3.json"), "--output", str(root / "out3.json")).returncode == 0

        # Negative test: Chinese translation of English target MUST hard-fail
        bad_lang = json.loads(json.dumps(good_en))
        bad_lang["result"]["targets"][0]["replacement_text"] = "该构造示例展示了12名学生自述的语码转换模式（Smith & Lee, 2020; Wang, 2021）。"
        write_json(w3 / "bad_lang.json", bad_lang)
        assert run_tool("audit", "--extracted", str(w3 / "targets_extracted.json"), "--candidate", str(w3 / "bad_lang.json")).returncode != 0


if __name__ == "__main__":
    test_w5_v2_comprehensive()
    print("ALL W05 V2 SELFTESTS PASSED (2/2 comprehensive suites)")
