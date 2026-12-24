"""Plan writer calls and merge partial schema-v2 results without inventing new citations."""
from __future__ import annotations

from ..errors import Stop
from .chunking import block_id, block_text, chunk
from .validator import check_fact, norm

MAX_CHARS = 200_000


def plan(blocks, max_chars=MAX_CHARS):
    pieces = chunk(blocks, max_chars)
    if not pieces:
        raise Stop("没有可供精读的正文。请检查 PDF 和解析结果，未开始看图或主笔精读。")
    for piece in pieces:
        for b in piece.blocks:
            if len(block_text(b)) + 20 > max_chars:
                raise Stop(f"第 {b.physical_page} 页单个原文块过长，无法安全拆分。请检查该页表格或解析结果。"
                           "解析缓存保留，未开始看图或主笔精读。")
    # On long inputs leave room for figure context and model output.
    return chunk(blocks, min(max_chars, 60_000)) if len(pieces) > 1 else pieces


def has_evidence(raw, piece, manifest, template_spec):
    """Reject empty/malformed responses before paying for any more chunks."""
    from .validator_v2 import validate_v2
    try:
        local = validate_v2(raw, piece.blocks, manifest, template_spec)
    except (AttributeError, TypeError, ValueError, KeyError, IndexError):
        return False
    return bool(local.stats["statements_and_tables_ok"] or any(
        f.get("label") == "PAPER" for f in local.facts))


def _combine(target, part):
    """Keep the first populated scalar/statement intact. Append distinct ordered collections."""
    for key, val in part.items():
        if not val or key.startswith("_"):
            continue
        old = target.get(key)
        if not old:
            target[key] = val
        elif isinstance(old, list) and isinstance(val, list):
            old.extend(x for x in val if x not in old)
        elif isinstance(old, dict) and isinstance(val, dict) and not (
                "label" in old or "basis_block_ids" in old or "block_id" in old):
            _combine(old, val)


def _scope(obj, ids, rejected, chunk_no):
    """A guessed ID that exists only in another request must not pass full-paper validation."""
    if isinstance(obj, list):
        return [_scope(x, ids, rejected, chunk_no) for x in obj]
    if not isinstance(obj, dict):
        return obj
    refs = obj.get("basis_block_ids")
    if refs is not None and (not isinstance(refs, list) or any(not isinstance(i, str) or i not in ids for i in refs)):
        rejected.append({"where": f"chunk.{chunk_no}", "item": obj, "reason": "引用了本段以外的原文块"})
        return {**obj, "basis_block_ids": []}
    return {k: _scope(v, ids, rejected, chunk_no) for k, v in obj.items()}


def merge(parts, pieces):
    merged, accepted, conflicts, rejected = {}, {}, set(), []
    for piece, part in zip(pieces, parts, strict=True):
        idx = {block_id(b): b for b in piece.blocks}
        part = _scope(part, idx, rejected, piece.index + 1)
        meta = part.pop("meta", None) or {}
        facts = part.pop("facts", None) or []
        if not isinstance(meta, dict) or not isinstance(facts, list):
            raise Stop(f"第 {piece.index + 1} 段的元数据或事实格式无效，未写入笔记。")
        fields = [("meta", k, v) for k, v in meta.items()]
        fields += [("fact", f.get("field"), f) for f in facts if isinstance(f, dict)]
        for kind, name, value in fields:
            if not isinstance(name, str) or not isinstance(value, dict) or value.get("label") != "PAPER":
                continue
            if kind == "meta":
                value = {**value, "context": value.get("context") or value.get("value")}
            reason = check_fact(value, idx)
            if reason:
                rejected.append({"where": f"chunk.{piece.index + 1}.{name}", "item": value, "reason": reason})
                continue
            key = (kind, name)
            prev = accepted.setdefault(key, value)
            if norm(prev["value"]) != norm(value["value"]):
                if key not in conflicts:
                    rejected.append({"where": name, "item": prev, "reason": "分段结果不同，待核对"})
                rejected.append({"where": name, "item": value, "reason": "分段结果不同，待核对"})
                conflicts.add(key)
        # Later key results can have their own basis even when the summary slot is taken.
        result = (part.get("three_minute") or {}).get("key_result")
        first = (merged.get("three_minute") or {}).get("key_result")
        if first and result and result != first and isinstance(result, dict) and result.get("label") == "PAPER":
            sections = merged.setdefault("sections", {})
            section = sections["s4"] = sections.get("s4") or {}
            section["paragraphs"] = (section.get("paragraphs") or []) + [result]
        _combine(merged, part)
    merged["meta"] = {k: v for (kind, k), v in accepted.items() if kind == "meta" and (kind, k) not in conflicts}
    merged["facts"] = [v for key, v in accepted.items() if key[0] == "fact" and key not in conflicts]
    for _, name in sorted(conflicts):
        merged.setdefault("unknowns", []).append({"item": f"分段字段冲突：{name}",
                                                 "why": "不同原文块中的值不同，请核对证据档案中的原文和页码。"})
    merged["_chunk_rejected"] = rejected
    return merged
