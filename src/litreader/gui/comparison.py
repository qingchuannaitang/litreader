"""Local cross-paper comparison. Preserve each archived value, unit, time point and source."""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path

from ..analysis.quote_translation import lookup
from . import evidence, runner

LIMIT = 5
# Only explicit aliases. In particular, subgroup n and total N are not interchangeable.
FIELDS = {
    "研究设计": ("study_design", "research_design"),
    "研究对象": ("participants", "study_population", "population"),
    "总样本量": ("sample_size_total", "total_sample_size", "n_total", "total_n"),
    "样本量": ("sample_size", "n"),
    "组别与人数": ("groups_and_sizes",),
    "干预措施": ("intervention", "interventions"),
    "暴露因素": ("exposure",),
    "对照组": ("control", "control_group", "comparator"),
    "主要结局": ("primary_outcome", "primary_outcomes", "primary_endpoint", "primary_endpoints"),
    "次要结局": ("secondary_outcome", "secondary_outcomes", "secondary_endpoint"),
    "效应量": ("effect_size", "effect_estimate"),
    "置信区间": ("confidence_interval",),
    "P 值": ("p_value",),
    "随访时间": ("follow_up", "followup", "follow_up_duration", "followup_duration", "follow_up_period"),
    "平均年龄": ("mean_age",),
}
ALIASES = {key: title for title, keys in FIELDS.items() for key in keys}


def candidates(rows, current=None):
    """A later cancellation must not hide a completed reading. Prefer the explicitly opened version."""
    items = ([current] if current else []) + rows
    complete = [r for r in items if (r.get("status") or r.get("status_code")) == "DRY_RUN_COMPLETE"
                and r.get("evidence")]
    return [dict(r, row=r.get("row") or runner.paper_row(r)) for r in runner.dedup_papers(complete)]


@dataclass
class Paper:
    receipt: dict
    cells: dict[str, list[evidence.Entry]]

    @property
    def row(self):
        return self.receipt["row"]


def compare(selected):
    if not 2 <= len(selected) <= LIMIT or len({runner.paper_key(r) for r in selected}) != len(selected):
        raise ValueError(f"请选择 2–{LIMIT} 篇不同的论文。")
    papers = []
    for receipt in selected:
        facts, _, message = evidence.load(receipt)
        cells = {}
        for fact in facts:
            if fact.value.upper() == "UNKNOWN":
                continue
            key = re.sub(r"[- ]+", "_", fact.field.lower())
            title = ALIASES.get(key, fact.field)
            cells.setdefault(title, []).append(fact)
        if not cells:
            reason = message or "没有可定位的原文摘录。"
            raise ValueError(f"《{receipt['row']['title']}》{reason}请重新选择论文。")
        papers.append(Paper(receipt, cells))
    return papers


def fields(papers, shared=False):
    found = dict.fromkeys(k for paper in papers for k in paper.cells)
    ordered = [k for k in FIELDS if k in found] + [k for k in found if k not in FIELDS]
    return [k for k in ordered if not shared or all(k in paper.cells for paper in papers)]


def _md(text):
    # Keep untrusted text out of Markdown links, HTML and Obsidian embeds.
    flat = " ".join(str(text or "").split())
    return re.sub(r"([\\|\[\]*_~\x60])", r"\\\1", html.escape(flat, quote=False))


def markdown(papers, names, data_dir):
    """Export exactly the visible comparison, with portable footnotes, no local paths or live PDF links."""
    def row(values):
        return "| " + " | ".join(values) + " |"

    titles = [f"{i}. {_md(p.row['title'])}" for i, p in enumerate(papers, 1)]
    lines = ["# 多篇论文对比", "", "> 摘自本地证据档案。— 表示没有对应摘录。请核对人群、单位与时间点，AI 译文仅供参考。",
             "", row(["对比项", *titles]), row(["---"] * (len(papers) + 1))]
    notes = []
    for name in names:
        cols = [_md(name)]
        for i, paper in enumerate(papers, 1):
            parts = []
            for entry in paper.cells.get(name, []):
                ref = f"[^{len(notes) + 1}]"
                parts.append(_md(entry.value) + " " + ref)
                source = f"论文 {i} · {_md(entry.field)} · {entry.key} · 第 {entry.page} 页 · {entry.block}"
                zh = lookup(data_dir, entry.excerpt)
                notes.append(f"{ref}: {source}　{_md(entry.excerpt)}" + (f"　AI 参考译文　{_md(zh)}" if zh else ""))
            cols.append("；".join(parts) or "—")
        lines.append(row(cols))
    lines.extend(["", "## 论文来源", ""])
    for title, p in zip(titles, papers):
        lines.append(" · ".join([title, *[_md(p.row[k]) for k in ("meta", "date") if p.row.get(k)]]))
    return "\n".join(lines + ["", *notes, ""])


def save(path, papers, names, data_dir):
    target = Path(path)
    if target.suffix.lower() != ".md":
        target = target.with_name(target.name + ".md")
    content = markdown(papers, names, data_dir)
    with target.open("x", encoding="utf-8") as out:
        out.write(content)
    return target
