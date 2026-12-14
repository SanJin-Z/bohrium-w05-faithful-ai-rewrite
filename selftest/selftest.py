#!/usr/bin/env python3
"""Offline self-test suite for w05-faithful-ai-rewrite (TemporaryDirectory only).
Builds both Chinese and English synthetic .docx fixtures with highlights and native comments."""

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
  <Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>
</Types>"""

RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>
</Relationships>"""


def write_docx(path: Path, paragraphs: list[tuple[str, bool, str]], comment_text: str) -> None:
    p_xml = []
    for idx, (text, hl, cid) in enumerate(paragraphs):
        hl_tag = "<w:rPr><w:highlight w:val=\"yellow\"/></w:rPr>" if hl else ""
        if cid:
            p_xml.append(
                f"<w:p><w:commentRangeStart w:id=\"{cid}\"/><w:r>{hl_tag}<w:t>{escape(text)}</w:t></w:r>"
                f"<w:commentRangeEnd w:id=\"{cid}\"/><w:r><w:commentReference w:id=\"{cid}\"/></w:r></w:p>"
            )
        else:
            p_xml.append(f"<w:p><w:r>{hl_tag}<w:t>{escape(text)}</w:t></w:r></w:p>")
    doc_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{''.join(p_xml)}</w:body></w:document>"""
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


def test_zh_and_en_rewrite_audits() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # Suite 1: Chinese wind-blade proposal (E01 keep exception + E02 rewrite)
        c1 = root / "C01"
        write_docx(
            c1 / "materials" / "C01_SYN.docx",
            [
                ("未编号背景段：本段落不在修改范围内。", False, ""),
                ("[E01] 本方案拟在30米测试台架开展声学检测，具体验收阈值尚待后续标定。", True, "1"),
                ("[E02] 值得注意的是，这一概念方案深刻彰显了高达95%检出潜力的里程碑意义（Zhang et al., 2024），其拟验证精度仍待冻结。", True, ""),
            ],
            "E01 已清晰说明路线与未开展状态可原样保留；E02 去除套话拔高并保留拟验证状态与引文。",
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
        assert ext1["expected_target_ids"] == ["E01", "E02"]
        assert "(Zhang et al., 2024)" in ext1["targets"][1]["locked_citations"]

        cand1 = {
            "case_id": "C01_SYN",
            "result": {
                "targets": [
                    {
                        "target_id": "E01",
                        "action": "keep",
                        "replacement_text": "本方案拟在30米测试台架开展声学检测，具体验收阈值尚待后续标定。",
                        "fidelity_checklist": {
                            "facts_and_numbers_preserved": True,
                            "research_status_preserved": True,
                            "citations_and_attribution_preserved": True,
                            "comparison_and_scope_preserved": True,
                            "language_preserved": True,
                            "notes": "原句已直接交代拟开展台架测试与待定阈值，按例外原则原样保留。",
                        },
                    },
                    {
                        "target_id": "E02",
                        "action": "rewrite",
                        "replacement_text": "该概念方案预计可支持95%的检出目标（Zhang et al., 2024），其具体拟验证精度阈值尚待后续测试冻结。",
                        "fidelity_checklist": {
                            "facts_and_numbers_preserved": True,
                            "research_status_preserved": True,
                            "citations_and_attribution_preserved": True,
                            "comparison_and_scope_preserved": True,
                            "language_preserved": True,
                            "notes": "删除“值得注意的是”“深刻彰显”“里程碑意义”，保留95%目标、引文及待冻结状态。",
                        },
                    },
                ]
            },
            "evidence": [{"location": "C01_SYN.docx", "note": "仅修改E02，E01原样保留"}],
            "status": {"code": "success", "reason": ""},
            "uncertainties": [],
        }
        write_json(w1 / "cand.json", cand1)
        assert run_tool("audit", "--extracted", str(w1 / "targets_extracted.json"), "--candidate", str(w1 / "cand.json"), "--out", str(w1 / "audit.json")).returncode == 0
        assert run_tool("finalize", "--extracted", str(w1 / "targets_extracted.json"), "--candidate", str(w1 / "cand.json"), "--audit", str(w1 / "audit.json"), "--output", str(root / "out1.json")).returncode == 0

        # Suite 2: English manuscript must stay English, keep citations & self-reported status
        c3 = root / "C03"
        write_docx(
            c3 / "materials" / "C03_SYN.docx",
            [
                ("[E01] Notably, it is pivotal to delve into how 12 students' self-reported code-switching patterns function in this constructed example (Lee, 2023).", True, "1"),
            ],
            "Rewrite in English; keep 12 students, self-reported status, constructed example, and (Lee, 2023).",
        )
        write_json(c3 / "input.json", {"case_id": "C03_SYN", "material": {"path": "materials/C03_SYN.docx", "format": "docx"}})
        w3 = root / "work3"
        assert run_tool("extract", "--input", str(c3 / "input.json"), "--work", str(w3)).returncode == 0

        good_en = {
            "case_id": "C03_SYN",
            "result": {
                "targets": [
                    {
                        "target_id": "E01",
                        "action": "rewrite",
                        "replacement_text": "This constructed example illustrates how 12 students' self-reported code-switching practices operate in context (Lee, 2023).",
                        "fidelity_checklist": {
                            "facts_and_numbers_preserved": True,
                            "research_status_preserved": True,
                            "citations_and_attribution_preserved": True,
                            "comparison_and_scope_preserved": True,
                            "language_preserved": True,
                            "notes": "Removed 'Notably, it is pivotal to delve into' while preserving English, 12, self-reported, constructed example, and (Lee, 2023).",
                        },
                    }
                ]
            },
            "evidence": [{"location": "C03_SYN.docx", "note": "English language lock verified"}],
            "status": {"code": "success", "reason": ""},
            "uncertainties": [],
        }
        write_json(w3 / "good_en.json", good_en)
        assert run_tool("audit", "--extracted", str(w3 / "targets_extracted.json"), "--candidate", str(w3 / "good_en.json")).returncode == 0

        # Negative test A: Chinese translation of English target must fail language lock
        bad_lang = json.loads(json.dumps(good_en))
        bad_lang["result"]["targets"][0]["replacement_text"] = "该构造示例展示了12名学生自述的语码转换模式（Lee, 2023）。"
        write_json(w3 / "bad_lang.json", bad_lang)
        assert run_tool("audit", "--extracted", str(w3 / "targets_extracted.json"), "--candidate", str(w3 / "bad_lang.json")).returncode != 0

        # Negative test B: Dropped citation must fail
        bad_cite = json.loads(json.dumps(good_en))
        bad_cite["result"]["targets"][0]["replacement_text"] = "This constructed example illustrates 12 students' self-reported practices."
        write_json(w3 / "bad_cite.json", bad_cite)
        assert run_tool("audit", "--extracted", str(w3 / "targets_extracted.json"), "--candidate", str(w3 / "bad_cite.json")).returncode != 0

        # Negative test C: Dropped number must fail
        bad_num = json.loads(json.dumps(good_en))
        bad_num["result"]["targets"][0]["replacement_text"] = "This constructed example illustrates students' self-reported practices (Lee, 2023)."
        write_json(w3 / "bad_num.json", bad_num)
        assert run_tool("audit", "--extracted", str(w3 / "targets_extracted.json"), "--candidate", str(w3 / "bad_num.json")).returncode != 0


if __name__ == "__main__":
    test_zh_and_en_rewrite_audits()
    print("ALL W05 SELFTESTS PASSED (2/2 zh+en suites)")
