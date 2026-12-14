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

TARGET_ID_RE = re.compile(r"(?<![A-Za-z0-9])(E0?[1-9]|E1\d)(?![A-Za-z0-9])")
HEAD_ID_RE = re.compile(r"^\s*(?:[\[【第]\s*)?(E0?[1-9]|E1\d)(?:\s*[\]】段:：\.\-—、\s]|$)")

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


def norm_tid(raw: str) -> str:
    m = re.match(r"^E(\d+)$", raw.strip(), re.I)
    if not m:
        return raw.strip().upper()
    n = int(m.group(1))
    return f"E{n:02d}"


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


def to_halfwidth_digits(text: str) -> str:
    trans = str.maketrans("０１２３４５６７８９．％", "0123456789.%")
    return (text or "").translate(trans)


def extract_numbers(text: str) -> List[str]:
    """Extract substantive numeric tokens while ignoring target IDs (E01-E19) and mechanical list markers."""
    s = to_halfwidth_digits(text)
    s = TARGET_ID_RE.sub(" ", s)
    # Remove mechanical enumeration markers like (1), (2), 1., 2. at start of clause/line
    s = re.sub(r"(?:^|(?<=[\s;；，,。:：]))[\(（\[]?\d{1,2}[\)）\]\.、](?=\s|[^\d\.%])", " ", s)
    return sorted(set(re.findall(r"(?<![A-Za-z_])[-+]?\d+(?:\.\d+)?%?", s)))


def normalize_single_cite(raw_cite: str) -> str:
    s = re.sub(r"\s+", " ", raw_cite.strip())
    return s


def extract_citations(text: str) -> List[str]:
    """Extract atomic author-year (parenthetical & narrative) and numeric bracket citations."""
    cites: Set[str] = set()
    norm = (text or "").replace("（", "(").replace("）", ")").replace("【", "[").replace("】", "]")

    # 1. Parenthetical citation groups: (Smith, 2020; Wang & Lee, 2021; Chen et al., 2022a)
    for grp in re.findall(r"\(([^()]{3,160})\)", norm):
        if not re.search(r"\b(?:19|20)\d{2}[a-z]?\b", grp):
            continue
        for part in grp.split(";"):
            p = part.strip()
            if re.search(r"[A-Za-z\u4e00-\u9fff].*\b(?:19|20)\d{2}[a-z]?\b", p):
                cites.add(f"({normalize_single_cite(p)})")

    # 2. Narrative citations: Smith (2020), Smith & Lee (2020), Chen et al. (2022a)
    narr_pat = r"([A-Z][A-Za-z\-]+(?:\s+(?:&|and)\s+[A-Z][A-Za-z\-]+|\s+et\s+al\.)?)\s*\(((?:19|20)\d{2}[a-z]?)\)"
    for author, year in re.findall(narr_pat, norm):
        cites.add(f"({normalize_single_cite(author)}, {year})")

    # 3. Numeric bracket citations: [1], [1, 2], [1-3]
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
    pstyle_el = p_el.find("./w:pPr/w:pStyle", NS)
    style = pstyle_el.attrib.get(wtag("val"), "") if pstyle_el is not None else ""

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
        "style": style,
        "text": full_txt,
        "highlights": hl_spans,
        "comments": p_comments,
    }


def parse_docx(docx_path: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Dict[str, str]], Dict[str, List[str]]]:
    """Parse body paragraphs separately from tables so instruction tables never shadow target body paragraphs."""
    with zipfile.ZipFile(docx_path, "r") as zf:
        comments_map = parse_comments_xml(zf)
        doc_root = ET.fromstring(zf.read("word/document.xml"))
        body = doc_root.find("w:body", NS)
        body_paragraphs: List[Dict[str, Any]] = []
        tables: List[Dict[str, Any]] = []
        table_guidance: Dict[str, List[str]] = {}
        if body is None:
            return body_paragraphs, tables, comments_map, table_guidance

        p_idx = 0
        t_idx = 0
        for child in body:
            if child.tag == wtag("p"):
                p_idx += 1
                info = parse_paragraph(child, comments_map, f"P{p_idx}")
                if info["text"] or info["highlights"] or info["comments"]:
                    body_paragraphs.append(info)
            elif child.tag == wtag("tbl"):
                t_idx += 1
                rows: List[List[str]] = []
                for tr in child.findall("w:tr", NS):
                    r_cells: List[str] = []
                    for tc in tr.findall("w:tc", NS):
                        ctext = []
                        for cp in tc.findall("w:p", NS):
                            ci = parse_paragraph(cp, comments_map, f"T{t_idx}")
                            if ci["text"]:
                                ctext.append(ci["text"])
                        cell_str = "\n".join(ctext)
                        r_cells.append(cell_str)
                    rows.append(r_cells)
                    row_joined = " | ".join([c for c in r_cells if c])
                    for raw_tid in TARGET_ID_RE.findall(row_joined):
                        tid = norm_tid(raw_tid)
                        table_guidance.setdefault(tid, []).append(row_joined)
                tables.append({"table_id": f"T{t_idx}", "rows": rows})
        return body_paragraphs, tables, comments_map, table_guidance


def detect_id_in_block(blk: Dict[str, Any], head_only: bool = False) -> Optional[str]:
    txt = blk.get("text", "")
    if head_only:
        mh = HEAD_ID_RE.match(txt)
        if mh:
            return norm_tid(mh.group(1))
    else:
        m = TARGET_ID_RE.search(txt)
        if m:
            return norm_tid(m.group(1))
    for c in blk.get("comments", []):
        mc = TARGET_ID_RE.search(c.get("text", ""))
        if mc:
            return norm_tid(mc.group(1))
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

    body_paragraphs, tables, comments_map, table_guidance = parse_docx(docx_path)

    # Track section headings for every body paragraph
    headings: List[str] = []
    cur_h = ""
    for blk in body_paragraphs:
        st = blk.get("style", "")
        txt = blk.get("text", "")
        if "Heading" in st or (len(txt) <= 80 and re.match(r"^([一二三四五六七八九十]+、|\d+(?:\.\d+)*\s+|#{1,3}\s+)", txt)):
            cur_h = txt
        headings.append(cur_h)

    # Priority selection on body paragraphs ONLY (never shadowed by header/instruction tables):
    # Tier 1: Highlighted paragraphs with explicit ID in text/comments
    # Tier 2: Highlighted paragraphs without explicit ID (assigned sequentially)
    # Tier 3: Non-highlighted paragraphs starting with [E01]/E01:/第E01段
    selected_indices: Dict[int, str] = {}
    seen_tids: Set[str] = set()

    for idx, blk in enumerate(body_paragraphs):
        if blk.get("highlights"):
            tid = detect_id_in_block(blk, head_only=False)
            if tid and tid not in seen_tids:
                selected_indices[idx] = tid
                seen_tids.add(tid)

    auto_seq = 0
    for idx, blk in enumerate(body_paragraphs):
        if idx in selected_indices:
            continue
        if blk.get("highlights"):
            while True:
                auto_seq += 1
                cand_tid = f"E{auto_seq:02d}"
                if cand_tid not in seen_tids:
                    break
            selected_indices[idx] = cand_tid
            seen_tids.add(cand_tid)

    for idx, blk in enumerate(body_paragraphs):
        if idx in selected_indices:
            continue
        tid = detect_id_in_block(blk, head_only=True)
        if tid and tid not in seen_tids:
            selected_indices[idx] = tid
            seen_tids.add(tid)

    targets: List[Dict[str, Any]] = []
    for idx in sorted(selected_indices.keys()):
        blk = body_paragraphs[idx]
        tid = selected_indices[idx]
        txt = blk["text"]
        clean_txt = re.sub(r"^\s*[\[【第]?\s*" + re.escape(tid) + r"\s*[\]】段]?[:：\s\-—、]*", "", txt).strip()
        target_prose = clean_txt or txt
        lang = detect_language(target_prose)
        targets.append(
            {
                "target_id": tid,
                "location": blk["location"],
                "section_heading": headings[idx],
                "language": lang,
                "original_paragraph": txt,
                "clean_paragraph": target_prose,
                "highlights": blk.get("highlights", []),
                "comments": blk.get("comments", []),
                "table_guidance": table_guidance.get(tid, []),
                "prev_paragraph": body_paragraphs[idx - 1]["text"] if idx > 0 else "",
                "next_paragraph": body_paragraphs[idx + 1]["text"] if idx + 1 < len(body_paragraphs) else "",
                "locked_numbers": extract_numbers(target_prose),
                "locked_citations": extract_citations(target_prose),
                "status_anchors": extract_status_markers(target_prose),
            }
        )

    # Sort targets naturally by numeric suffix when IDs are E01..E09
    targets.sort(key=lambda t: (int(re.sub(r"\D", "", t["target_id"]) or 999), t["target_id"]))

    # Extract top editorial notes (paragraphs before first target, or first 5 paragraphs)
    first_target_idx = min(selected_indices.keys()) if selected_indices else min(5, len(body_paragraphs))
    editorial_preamble = [b["text"] for b in body_paragraphs[:first_target_idx] if b["text"]]

    extracted = {
        "ok": True,
        "extracted_at": now_iso(),
        "case_id": cfg.get("case_id"),
        "difficulty": cfg.get("difficulty"),
        "case_specific_instruction": cfg.get("case_specific_instruction"),
        "docx_path": str(docx_path),
        "docx_sha256": hashlib.sha256(docx_path.read_bytes()).hexdigest(),
        "editorial_preamble": editorial_preamble,
        "expected_target_ids": [t["target_id"] for t in targets],
        "targets": targets,
        "tables": tables,
        "total_comments": len(comments_map),
        "document_blocks": body_paragraphs,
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
        tid = norm_tid(str(item.get("target_id") or ""))
        if not tid:
            errors.append(f"targets[{idx}] missing target_id")
            continue
        seen_ids.append(tid)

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

        if tid not in target_map:
            warnings.append(f"{tid}: not in heuristic extracted target set; verify target_id exists in Word.")
            continue

        orig = target_map[tid]
        # Hard check only for clear language drift on substantive prose (>= 5 words / >= 5 chars)
        rep_lang = detect_language(rep)
        orig_prose = orig.get("clean_paragraph", "")
        if len(orig_prose) >= 12 and rep_lang != orig["language"]:
            errors.append(f"{tid}: language drift! Original is '{orig['language']}' but replacement_text detected as '{rep_lang}'")

        # Advisory fidelity checks (warnings, never falsely block finalize)
        orig_nums = set(orig.get("locked_numbers", []))
        rep_nums = set(extract_numbers(rep))
        lost_nums = sorted(orig_nums - rep_nums)
        new_nums = sorted(rep_nums - orig_nums)
        if lost_nums:
            warnings.append(f"{tid}: numeric tokens absent in rewrite (verify not dropped): {lost_nums}")
        if new_nums:
            warnings.append(f"{tid}: new numeric tokens in rewrite (verify grounded in context): {new_nums}")

        orig_cites = set(orig.get("locked_citations", []))
        rep_cites = set(extract_citations(rep))
        lost_cites = sorted(orig_cites - rep_cites)
        if lost_cites:
            warnings.append(f"{tid}: citations absent or reformatted in rewrite (verify attribution): {lost_cites}")

        orig_anchors = orig.get("status_anchors", [])
        if orig_anchors and not extract_status_markers(rep):
            warnings.append(
                f"{tid}: original contains research-status markers {orig_anchors} absent verbatim in replacement_text; verify no plan/example/self-report was upgraded to completed research."
            )

    expected_ids = ext.get("expected_target_ids", [])
    if len(seen_ids) != len(set(seen_ids)):
        errors.append(f"Duplicate target_ids: {seen_ids}")
    missing = [x for x in expected_ids if x not in seen_ids]
    if missing:
        warnings.append(f"Extracted targets missing from candidate output: {missing}")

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
    print(json.dumps({"ok": True, "output": str(out_p), "case_id": cand["case_id"], "warnings": audit.get("warnings", [])}, ensure_ascii=False))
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
