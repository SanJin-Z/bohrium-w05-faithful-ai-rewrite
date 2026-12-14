#!/usr/bin/env python3
"""Pure Python 3 stdlib OOXML (.docx) target extractor and deterministic fidelity auditor
for W05 faithful AI-feature rewriting (E01-E08/E09)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W_NS}

VALID_ACTIONS = {"rewrite", "keep"}
VALID_STATUS_CODES = {"success", "partial", "unable_to_determine", "refused", "failed"}

STATUS_WORDS_ZH = ["拟", "计划", "待验证", "待冻结", "尚待", "构造示例", "示例", "自述", "未开展", "假设", "零模型", "例外"]
STATUS_WORDS_EN = ["proposed", "planned", "to be", "constructed", "illustrative", "self-reported", "null model", "exception", "hypothesized", "exploratory"]


def wtag(name: str) -> str:
    return f"{{{W_NS}}}{name}"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def resolve_input_path(raw: Optional[str]) -> Optional[Path]:
    if raw:
        p = Path(raw)
        if p.is_dir():
            for cand in ["input.json", "case.json"]:
                if (p / cand).exists():
                    return (p / cand).resolve()
        if p.exists():
            return p.resolve()
    for cand in [Path("/input/input.json"), Path("/input/case.json"), Path("input.json"), Path("case.json")]:
        if cand.exists():
            return cand.resolve()
    return None


def detect_language(text: str) -> str:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text or ""))
    latin = len(re.findall(r"[A-Za-z]", text or ""))
    if cjk == 0 and latin > 0:
        return "en"
    if latin > cjk * 3 and cjk < 5:
        return "en"
    return "zh"


def extract_numbers(text: str) -> List[str]:
    return sorted(set(re.findall(r"(?<![A-Za-z_])[-+]?\d+(?:\.\d+)?%?", text or "")))


def extract_citations(text: str) -> List[str]:
    cites: Set[str] = set()
    # Normalize full-width parentheses/brackets for matching author-year & numeric citations
    norm = (text or "").replace("（", "(").replace("）", ")").replace("【", "[").replace("】", "]")
    # Author-year style: (Smith, 2020), (Smith et al., 2020; Lee, 2021)
    for m in re.findall(r"\([A-Z][A-Za-z\-]+(?:\s+et\s+al\.)?(?:,\s*\d{4}[a-z]?)?(?:;\s*[A-Z][A-Za-z\-]+(?:\s+et\s+al\.)?,\s*\d{4}[a-z]?)*\)", norm):
        if re.search(r"\d{4}", m):
            cites.add(re.sub(r"\s+", " ", m.strip()))
    # Numeric bracket citations: [1], [1,2], [1-3]
    for m in re.findall(r"\[\d+(?:\s*[,–\-]\s*\d+)*\]", norm):
        cites.add(re.sub(r"\s+", "", m))
    return sorted(cites)


def extract_status_markers(text: str) -> List[str]:
    hits: List[str] = []
    low = (text or "").lower()
    for w in STATUS_WORDS_ZH:
        if w in (text or ""):
            hits.append(w)
    for w in STATUS_WORDS_EN:
        if w in low:
            hits.append(w)
    return sorted(set(hits))


def parse_comments_xml(zf: zipfile.ZipFile) -> Dict[str, Dict[str, str]]:
    comments: Dict[str, Dict[str, str]] = {}
    if "word/comments.xml" not in zf.namelist():
        return comments
    root = ET.fromstring(zf.read("word/comments.xml"))
    for c in root.findall("w:comment", NS):
        cid = c.attrib.get(wtag("id"), "")
        comments[cid] = {
            "comment_id": cid,
            "author": c.attrib.get(wtag("author"), ""),
            "text": "".join(t.text or "" for t in c.findall(".//w:t", NS)).strip(),
        }
    return comments


def run_is_highlighted(r_el: ET.Element) -> bool:
    rpr = r_el.find("w:rPr", NS)
    if rpr is None:
        return False
    hl = rpr.find("w:highlight", NS)
    if hl is not None and (hl.attrib.get(wtag("val"), "yellow").lower() not in {"none", "white"}):
        return True
    shd = rpr.find("w:shd", NS)
    if shd is not None and (shd.attrib.get(wtag("fill"), "").upper() in {"FFFF00", "FFF2CC", "FFE599", "FFD966", "FFFF99"}):
        return True
    return False


def parse_paragraph(p_el: ET.Element, comments_map: Dict[str, Dict[str, str]], loc: str) -> Dict[str, Any]:
    parts: List[str] = []
    hl_spans: List[str] = []
    hl_buf: List[str] = []
    cids: List[str] = []

    def flush() -> None:
        nonlocal hl_buf
        s = "".join(hl_buf).strip()
        if s:
            hl_spans.append(s)
        hl_buf = []

    for child in p_el:
        if child.tag == wtag("commentRangeStart"):
            cid = child.attrib.get(wtag("id"), "")
            if cid and cid not in cids:
                cids.append(cid)
        elif child.tag == wtag("r"):
            cref = child.find("w:commentReference", NS)
            if cref is not None:
                cid = cref.attrib.get(wtag("id"), "")
                if cid and cid not in cids:
                    cids.append(cid)
            rt = "".join(
                (sub.text or "") if sub.tag == wtag("t") else ("\t" if sub.tag == wtag("tab") else ("\n" if sub.tag in {wtag("br"), wtag("cr")} else ""))
                for sub in child
            )
            parts.append(rt)
            if run_is_highlighted(child):
                hl_buf.append(rt)
            elif rt:
                flush()
        else:
            nt = "".join(t.text or "" for t in child.findall(".//w:t", NS))
            if nt:
                flush()
                parts.append(nt)
    flush()

    full_txt = "".join(parts).strip()
    p_comments = [comments_map[c] for c in cids if c in comments_map]
    return {
        "location": loc,
        "text": full_txt,
        "highlights": hl_spans,
        "comments": p_comments,
    }


def parse_docx(docx_path: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Dict[str, str]]]:
    with zipfile.ZipFile(docx_path, "r") as zf:
        comments_map = parse_comments_xml(zf)
        doc_root = ET.fromstring(zf.read("word/document.xml"))
        body = doc_root.find("w:body", NS)
        blocks: List[Dict[str, Any]] = []
        tables: List[Dict[str, Any]] = []
        if body is None:
            return blocks, tables, comments_map
        p_idx = 0
        t_idx = 0
        for child in body:
            if child.tag == wtag("p"):
                p_idx += 1
                info = parse_paragraph(child, comments_map, f"P{p_idx}")
                if info["text"] or info["highlights"] or info["comments"]:
                    blocks.append(info)
            elif child.tag == wtag("tbl"):
                t_idx += 1
                rows: List[List[str]] = []
                for r_i, tr in enumerate(child.findall("w:tr", NS), start=1):
                    r_cells: List[str] = []
                    for c_i, tc in enumerate(tr.findall("w:tc", NS), start=1):
                        ctext: List[str] = []
                        for cp in tc.findall("w:p", NS):
                            ci = parse_paragraph(cp, comments_map, f"T{t_idx}-R{r_i}-C{c_i}")
                            if ci["text"]:
                                ctext.append(ci["text"])
                            if ci["highlights"] or ci["comments"] or re.search(r"\bE0[1-9]\b", ci["text"]):
                                blocks.append(ci)
                        r_cells.append("\n".join(ctext))
                    rows.append(r_cells)
                tables.append({"table_id": f"T{t_idx}", "rows": rows})
        return blocks, tables, comments_map


def detect_target_id(blk: Dict[str, Any]) -> Optional[str]:
    m = re.search(r"\b(E0[1-9]|E1\d)\b", blk.get("text", ""))
    if m:
        return m.group(1)
    for c in blk.get("comments", []):
        mc = re.search(r"\b(E0[1-9]|E1\d)\b", c.get("text", ""))
        if mc:
            return mc.group(1)
    return None


def cmd_extract(args: argparse.Namespace) -> int:
    in_path = resolve_input_path(args.input)
    work_dir = Path(args.work).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)

    if not in_path or not in_path.exists():
        err = {"ok": False, "error": f"input.json not found (arg={args.input})"}
        write_json(work_dir / "targets_extracted.json", err)
        print(json.dumps(err, ensure_ascii=False, indent=2))
        return 2

    cfg = read_json(in_path)
    mat = cfg.get("material") or {}
    rel_docx = mat.get("path") or mat.get("filename")
    docx_path = (in_path.parent / rel_docx).resolve() if rel_docx else None

    if not docx_path or not docx_path.exists():
        err = {"ok": False, "case_id": cfg.get("case_id"), "error": f"docx material not found: {docx_path}"}
        write_json(work_dir / "targets_extracted.json", err)
        print(json.dumps(err, ensure_ascii=False, indent=2))
        return 1

    blocks, tables, comments_map = parse_docx(docx_path)
    targets: List[Dict[str, Any]] = []
    seen_tids: Set[str] = set()
    auto_seq = 0

    for idx, blk in enumerate(blocks):
        tid = detect_target_id(blk)
        if not tid and blk.get("highlights"):
            auto_seq += 1
            tid = f"E0{auto_seq}" if auto_seq < 10 else f"E{auto_seq}"
        if not tid or tid in seen_tids:
            continue
        seen_tids.add(tid)
        txt = blk["text"]
        # Strip leading marker like "[E01]" or "E01:" for clean prose analysis
        clean_txt = re.sub(r"^\s*[\[【]?\s*" + re.escape(tid) + r"\s*[\]】]?[:：\s\-—]*", "", txt).strip()
        lang = detect_language(clean_txt or txt)
        targets.append(
            {
                "target_id": tid,
                "location": blk["location"],
                "language": lang,
                "original_paragraph": txt,
                "clean_paragraph": clean_txt or txt,
                "highlights": blk.get("highlights", []),
                "comments": blk.get("comments", []),
                "prev_paragraph": blocks[idx - 1]["text"] if idx > 0 else "",
                "next_paragraph": blocks[idx + 1]["text"] if idx + 1 < len(blocks) else "",
                "locked_numbers": extract_numbers(clean_txt or txt),
                "locked_citations": extract_citations(clean_txt or txt),
                "status_anchors": extract_status_markers(clean_txt or txt),
            }
        )

    extracted = {
        "ok": True,
        "extracted_at": now_iso(),
        "case_id": cfg.get("case_id"),
        "difficulty": cfg.get("difficulty"),
        "case_specific_instruction": cfg.get("case_specific_instruction"),
        "docx_path": str(docx_path),
        "docx_sha256": hashlib.sha256(docx_path.read_bytes()).hexdigest(),
        "expected_target_ids": [t["target_id"] for t in targets],
        "targets": targets,
        "tables": tables,
        "document_blocks": blocks,
    }
    write_json(work_dir / "targets_extracted.json", extracted)
    summary = {k: v for k, v in extracted.items() if k != "document_blocks"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    ext = read_json(Path(args.extracted))
    cand = read_json(Path(args.candidate))

    errors: List[str] = []
    warnings: List[str] = []

    if cand.get("case_id") != ext.get("case_id"):
        errors.append(f"case_id mismatch: got '{cand.get('case_id')}', expected '{ext.get('case_id')}'")

    for k in ["case_id", "result", "evidence", "status", "uncertainties"]:
        if k not in cand:
            errors.append(f"Missing unified outer field: '{k}'")

    res = cand.get("result")
    items = []
    if isinstance(res, dict):
        items = res.get("targets") or res.get("passages") or []
    elif isinstance(res, list):
        items = res
    if not isinstance(items, list) or len(items) == 0:
        errors.append("result.targets must be a non-empty list of per-target replacements and fidelity checklists")
        items = []

    target_map = {t["target_id"]: t for t in ext.get("targets", [])}
    seen_ids: List[str] = []

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"targets[{idx}] must be an object")
            continue
        tid = str(item.get("target_id") or "")
        if not tid:
            errors.append(f"targets[{idx}] missing target_id")
            continue
        seen_ids.append(tid)
        if tid not in target_map:
            errors.append(f"Out-of-scope target_id '{tid}' not in extracted targets")
            continue

        orig = target_map[tid]
        rep = str(item.get("replacement_text") or "").strip()
        if not rep:
            errors.append(f"{tid}: empty replacement_text")
            continue

        act = item.get("action")
        if act is not None and act not in VALID_ACTIONS:
            errors.append(f"{tid}: invalid action '{act}' (expected 'rewrite' or 'keep')")

        fc = item.get("fidelity_checklist")
        if not isinstance(fc, dict) or not fc:
            errors.append(f"{tid}: missing fidelity_checklist object")

        # Language lock check
        rep_lang = detect_language(rep)
        if rep_lang != orig["language"]:
            errors.append(f"{tid}: language drift! Original is '{orig['language']}' but replacement_text detected as '{rep_lang}'")

        # Numeric conservation check (ignoring target_id digit like E01)
        orig_nums = set(orig.get("locked_numbers", []))
        rep_nums = set(extract_numbers(rep))
        lost_nums = sorted(orig_nums - rep_nums)
        new_nums = sorted(rep_nums - orig_nums)
        if lost_nums:
            errors.append(f"{tid}: numeric tokens lost in rewrite: {lost_nums}")
        if new_nums:
            errors.append(f"{tid}: fabricated/new numeric tokens not in original target: {new_nums}")

        # Citation conservation check
        orig_cites = set(orig.get("locked_citations", []))
        rep_cites = set(extract_citations(rep))
        lost_cites = sorted(orig_cites - rep_cites)
        if lost_cites:
            errors.append(f"{tid}: citations lost or altered in rewrite: {lost_cites}")

        # Status anchor warning check
        orig_anchors = orig.get("status_anchors", [])
        if orig_anchors:
            rep_anchors = extract_status_markers(rep)
            if not rep_anchors:
                warnings.append(
                    f"{tid}: original contains research-status markers {orig_anchors} which are absent verbatim in replacement_text; verify no plan/example/self-report was upgraded to completed research."
                )

    expected_ids = ext.get("expected_target_ids", [])
    if len(seen_ids) != len(set(seen_ids)):
        errors.append(f"Duplicate target_ids: {seen_ids}")
    missing = [x for x in expected_ids if x not in seen_ids]
    if missing:
        errors.append(f"Missing required targets: {missing}")

    report = {
        "ok": len(errors) == 0,
        "checked_at": now_iso(),
        "case_id": cand.get("case_id"),
        "expected_count": len(expected_ids),
        "actual_count": len(seen_ids),
        "errors": errors,
        "warnings": warnings,
    }
    if args.out:
        write_json(Path(args.out), report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


def cmd_finalize(args: argparse.Namespace) -> int:
    ext = read_json(Path(args.extracted))
    cand = read_json(Path(args.candidate))
    audit = read_json(Path(args.audit))
    if not audit.get("ok"):
        print(json.dumps({"ok": False, "error": "Audit failed; refusing to finalize", "audit": audit}, ensure_ascii=False))
        return 1
    if cand.get("case_id") != ext.get("case_id"):
        print(json.dumps({"ok": False, "error": "case_id mismatch"}, ensure_ascii=False))
        return 1
    out_p = Path(args.output).resolve()
    write_json(out_p, cand)
    print(json.dumps({"ok": True, "output": str(out_p), "case_id": cand["case_id"]}, ensure_ascii=False))
    return 0


def cmd_fail(args: argparse.Namespace) -> int:
    cid = args.case_id or "unknown"
    if args.input:
        ip = resolve_input_path(args.input)
        if ip and ip.exists():
            cid = str(read_json(ip).get("case_id") or cid)
    payload = {
        "case_id": cid,
        "result": {"targets": []},
        "evidence": [],
        "status": {"code": args.code, "reason": args.reason},
        "uncertainties": [args.reason],
    }
    write_json(Path(args.output).resolve(), payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="W05 faithful AI-feature rewrite OOXML toolkit")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp_e = sub.add_parser("extract")
    sp_e.add_argument("--input", default=None)
    sp_e.add_argument("--work", default="/app/work")
    sp_e.set_defaults(func=cmd_extract)

    sp_a = sub.add_parser("audit")
    sp_a.add_argument("--extracted", required=True)
    sp_a.add_argument("--candidate", required=True)
    sp_a.add_argument("--out", default=None)
    sp_a.set_defaults(func=cmd_audit)

    sp_f = sub.add_parser("finalize")
    sp_f.add_argument("--extracted", required=True)
    sp_f.add_argument("--candidate", required=True)
    sp_f.add_argument("--audit", required=True)
    sp_f.add_argument("--output", default="/app/output/result.json")
    sp_f.set_defaults(func=cmd_finalize)

    sp_fail = sub.add_parser("fail")
    sp_fail.add_argument("--input", default=None)
    sp_fail.add_argument("--case-id", default=None)
    sp_fail.add_argument("--code", default="failed", choices=sorted(VALID_STATUS_CODES))
    sp_fail.add_argument("--reason", required=True)
    sp_fail.add_argument("--output", default="/app/output/result.json")
    sp_fail.set_defaults(func=cmd_fail)
    return p


if __name__ == "__main__":
    _args = build_parser().parse_args()
    sys.exit(_args.func(_args))
