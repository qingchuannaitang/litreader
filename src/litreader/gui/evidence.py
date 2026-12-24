"""Read the local evidence archive produced by render_evidence, without changing old notes."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..hashing import sha256_file

FACTS = "## 逐字核对通过的事实（原始值）"
UNKNOWN = "## UNKNOWN 登记"
LINK = re.compile(r"\[p([1-9]\d{0,5})\]\(zotero://open-pdf/library/items/([A-Z0-9]{8})\?page=\1\)")
ISSUE = re.compile(r"^\d+\. \*\*(.+?)\*\* — (.*?)　\x60impact=[^\x60]*\x60$")
NAMES = {
    "元数据 title_zh": "中文标题", "元数据 title_en": "英文标题", "元数据 authors": "作者",
    "元数据 year": "发表年份", "元数据 journal": "期刊", "元数据 doi": "DOI", "元数据 study_type": "研究类型",
    "n": "样本量", "sample_size_total": "总样本量", "sample_size": "样本量", "n_total": "总人数",
    "primary_outcome": "主要结局", "primary_endpoint": "主要终点", "effect_size": "效应量",
    "follow_up": "随访时间", "follow_up_duration": "随访时间", "study_design": "研究设计",
    "participants": "研究对象", "intervention": "干预措施", "control": "对照组",
    "p_value": "P 值", "confidence_interval": "置信区间", "mean_age": "平均年龄",
}


@dataclass(frozen=True)
class Entry:
    field: str
    value: str
    excerpt: str
    block: str = ""
    page: int | None = None
    key: str = ""

    @property
    def title(self):
        return NAMES.get(self.field.lower(), self.field)

    def matches(self, query: str):
        text = f"{self.title} {self.field} {self.value} {self.excerpt} {self.block}".casefold()
        return all(word in text for word in query.casefold().split())


def parse(text: str, expected_key: str):
    """Only accept the renderer's fact table and unresolved entries, never a link from free text."""
    facts, pending = [], []
    section = ""
    fenced = False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        if line.startswith("## "):
            section = line.strip()
        elif section == FACTS and line.startswith("| ") and line.endswith(" |"):
            cells = [s.strip().replace(r"\|", "|") for s in re.split(r"(?<!\\)\|", line[1:-1])]
            if len(cells) != 5:
                continue
            field, value, quote, block, link = cells
            if not all((field, value, quote)) or not re.fullmatch(r"b\d+", block):
                continue
            match = LINK.fullmatch(link)
            if match and match[2] == expected_key:
                facts.append(Entry(field, value, quote, block, int(match[1]), expected_key))
            else:
                pending.append(Entry(field, value, "无法确认附件或页码，请核对证据档案。\n" + quote, block))
        elif section == UNKNOWN:
            issue = ISSUE.fullmatch(line)
            if issue:  # resolved or malformed entries have a suffix and are excluded
                pending.append(Entry(issue[1].replace(r"\|", "|"), "", issue[2].replace(r"\|", "|")))
    return facts, pending


def load(receipt: dict):
    path = receipt.get("evidence")
    if not path:
        return [], [], "本次没有证据档案。"
    try:
        path = Path(path)
        if path.suffix.lower() != ".md" or not path.is_file():
            return [], [], "找不到证据档案，请检查文件是否已移动。"
        text = path.read_text("utf-8-sig")
    except (OSError, TypeError, ValueError):
        return [], [], "无法读取证据档案，请检查文件及编码。"
    key = (receipt.get("identity") or {}).get("attachment_key") or (receipt.get("paper") or {}).get("attachment_key")
    facts, pending = parse(text, key)
    msg = "" if facts or pending else "未找到可展示的原文摘录或待复核项，可查看统计或打开证据档案。"
    return facts, pending, msg


def checked_url(entry: Entry, receipt: dict, zotero_dir):
    """Recheck the current local attachment on demand before navigating to a historical page."""
    identity = receipt.get("identity") or {}
    key = identity.get("attachment_key") or (receipt.get("paper") or {}).get("attachment_key")
    digest = identity.get("pdf_sha256") or receipt.get("pdf_sha_after")
    if not entry.page or entry.key != key or not re.fullmatch(r"[A-Z0-9]{8}", entry.key):
        return None, "附件或页码不匹配，未跳转。"
    if not zotero_dir or not digest:
        return None, "缺少附件版本信息或 Zotero 路径，无法核对原页。"
    try:
        folder = Path(zotero_dir) / "storage" / key
        pdfs = [p for p in folder.iterdir() if p.suffix.lower() == ".pdf" and p.is_file() and not p.is_symlink()]
        if len(pdfs) != 1:
            return None, "未找到唯一的本地 PDF，请检查 Zotero 附件。"
        if sha256_file(pdfs[0]) != digest:
            return None, "PDF 已更换，页码可能变化。请在 Zotero 中核对版本。"
    except OSError:
        return None, "无法读取本地 PDF，请检查 Zotero 数据目录和附件同步状态。"
    return f"zotero://open-pdf/library/items/{key}?page={entry.page}", ""
