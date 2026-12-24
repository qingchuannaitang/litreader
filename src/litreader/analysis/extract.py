"""Run extraction over chunks with the configured fallback chain; merge chunk outputs."""
from __future__ import annotations

import json

from ..llm.jsonparse import loads_lenient
from ..llm.client import run_chain
from .chunking import chunk
from . import longpaper
from ..errors import Stop
from .schema import REQUIRED_FIELDS, SCHEMA_DOC

SYSTEM = ("你是严谨的医学文献信息抽取器。只依据给定的原文块抽取，不得使用外部知识，不得编造。"
          "输出 JSON。" + SCHEMA_DOC + "\nREQUIRED_FIELDS = " + json.dumps(REQUIRED_FIELDS))


def extract(blocks, chain, transport, env, max_chars=60000):
    results, runs = [], []
    chunks = chunk(blocks, max_chars)
    for c in chunks:
        msgs = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"原文块（第 {c.index+1}/{len(chunks)} 段，章节：{'、'.join(c.sections)}）：\n{c.render()}"}]
        r = run_chain(chain, msgs, transport, env)
        runs.append({"chunk": c.index, "model": r.model_used, "provider": r.provider_used,
                     "usage": r.usage, "latency_s": round(r.latency_s, 2), "attempts": r.attempts})
        try:
            results.append(json.loads(r.text))
        except ValueError:
            results.append({"facts": [], "claims": [], "_parse_error": True})
    merged = {"title_zh": None, "title_en": None, "facts": [], "claims": []}
    for r in results:
        for k in ("title_zh", "title_en"):
            if merged[k] is None or (merged[k] or {}).get("label") != "PAPER":
                merged[k] = r.get(k) or merged[k]
        merged["facts"] += r.get("facts") or []
        merged["claims"] += r.get("claims") or []
    return merged, runs, len(chunks)


def extract_v2(blocks, manifest, chain, transport, env, vision_obs: dict | None = None,
               max_chars=longpaper.MAX_CHARS, template_suffix: str | None = None, *,
               pieces=None, on_run=None, template_spec=None, session=None):
    """Keep the single-call contract, with a per-call callback for progress and accounting."""
    pieces = pieces if pieces is not None else longpaper.plan(blocks, max_chars)
    parts, calls = [], []
    for piece in pieces:
        step = session.step("writer", piece.index + 1) if session else None
        raw, run = _extract_piece(piece, len(pieces), manifest, chain, transport, env, vision_obs, template_suffix,
                                 invoke=step or run_chain)
        valid = not raw.get("_parse_error") and longpaper.has_evidence(raw, piece, manifest, template_spec)
        if step:
            step.finish(run, valid)
        if len(pieces) > 1:
            run.update(chunk=piece.index + 1, pages=sorted({b.physical_page for b in piece.blocks}))
        calls.append(run)
        if on_run:
            on_run(run, len(calls), len(pieces))
        if len(pieces) == 1:
            return raw, run
        if not valid:
            raise Stop(f"主笔第 {piece.index + 1}/{len(pieces)} 段未返回有效精读内容，未写入不完整笔记。"
                       "已完成调用可能产生费用，解析缓存已保留。")
        parts.append(raw)
    usage = {k: sum((r["usage"] or {}).get(k, 0) for r in calls) for k in ("prompt_tokens", "completion_tokens")}
    return longpaper.merge(parts, pieces), {"model": " / ".join(dict.fromkeys(r["model"] for r in calls)),
                                           "usage": usage, "chunks": calls}


def _extract_piece(piece, total, manifest, chain, transport, env, vision_obs, template_suffix, *, invoke):
    from .schema_v2 import DOC, META_FIELDS
    orders = {b.order for b in piece.blocks}
    figs = []
    for m in manifest:
        if total > 1 and m.get("caption_block") not in orders and not any(
                p.get("order") in orders for p in m["parts"]):
            continue
        line = {"id": m["id"], "kind": m["kind"], "caption": m["caption"], "pages": sorted({p["physical_page"] for p in m["parts"]})}
        if vision_obs and m["id"] in vision_obs:
            line["vision_observation_not_a_source_block"] = vision_obs[m["id"]]["finding"]
        figs.append(line)
    system = "输出 JSON。" + DOC + "\nMETA_FIELDS = " + json.dumps(META_FIELDS)
    if template_suffix:   # sandboxed, cleaned template data AFTER the program rules (templates/prompt.py)
        system += template_suffix
    if total > 1:
        system += (f"\n这是长文第 {piece.index + 1}/{total} 段。只提取本段直接支持的内容，保留原始块号与物理页。"
                   "缺失字段请省略，不能把本段未提及的内容判为全文缺失。不同人群、时间点的事实使用不同字段名。")
    user = (f"图表清单（视觉观察仅供参考，不能作为 basis_block_ids）：\n{json.dumps(figs, ensure_ascii=False)}\n\n"
            f"原文块：\n{piece.render()}")
    r = invoke(chain, [{"role": "system", "content": system}, {"role": "user", "content": user}], transport, env)
    run = {"model": r.model_used, "provider": r.provider_used, "usage": r.usage, "latency_s": round(r.latency_s, 2),
           "attempts": r.attempts}
    try:
        raw = loads_lenient(r.text)
        return (raw if isinstance(raw, dict) else {"_parse_error": True}), run
    except ValueError:
        return {"_parse_error": True}, run
