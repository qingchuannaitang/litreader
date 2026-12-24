"""Local, version-specific evidence snapshots. No access to a model or the note vault."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from itertools import groupby
from pathlib import Path

from ..analysis import quote_translation
from . import evidence
from .comparison import _md

UNFILED = "未分章"
NO_PROJECT = "未关联课题"


@dataclass(frozen=True)
class Favorite:
    entry: evidence.Entry
    title: str
    meta: str
    doi: str
    library: str
    parent: str
    pdf: str
    when: str
    source_project: str
    project: str
    chapter: str = UNFILED
    note: str = ""
    translation: str = ""
    archived: bool = False
    revision: int = 0

    @property
    def key(self):
        parts = [self.library, self.parent, self.pdf, self.when, self.source_project, asdict(self.entry)]
        return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()

    @property
    def source(self):
        version = self.pdf[:12] if self.pdf else "版本未知"
        return " · ".join(filter(None, (self.meta, self.doi, self.source_project,
                                       self.when.replace("T", " "), f"PDF {version}", f"附件 {self.entry.key}",
                                       f"精读时第 {self.entry.page} 页", self.entry.block)))

    def matches(self, query):
        text = "\n".join((self.title, self.source, self.project, self.chapter, self.entry.title,
                          self.entry.field, self.entry.value, self.entry.excerpt, self.translation, self.note))
        haystack = text.casefold()
        return all(word in haystack for word in query.casefold().split())


def eligible(entry):
    return (isinstance(entry.page, int) and 0 < entry.page <= 999999
            and bool(re.fullmatch(r"[A-Z0-9]{8}", entry.key) and re.fullmatch(r"b\d+", entry.block))
            and all(x.strip() and x.strip().upper() != "UNKNOWN" for x in (entry.field, entry.value, entry.excerpt)))


def snapshot(run, entry):
    from .runner import paper_row
    identity, paper, project = (run.get(k) or {} for k in ("identity", "paper", "project"))
    if not eligible(entry) or entry.key != (identity.get("attachment_key") or paper.get("attachment_key")):
        raise ValueError("无法确认摘录出处，未收藏。")
    row = run.get("row") or paper_row(run)
    title = run.get("project_title") or project.get("project_title")
    pid = run.get("project_id") or project.get("project_id")
    group = f"{title} · {pid}" if title and pid else title or pid or NO_PROJECT
    version = run.get("project_version") or project.get("project_version")
    source = f"{group} v{version}" if version else group
    doi = identity.get("doi") or paper.get("doi")
    return Favorite(entry, row["title"], row["meta"], f"DOI {doi}" if doi and doi != "UNKNOWN" else "",
                    identity.get("library") or "", identity.get("parent_key") or row["item_key"] or "",
                    identity.get("pdf_sha256") or run.get("pdf_sha_after") or "",
                    run.get("finished") or run.get("started") or "", source, group)


def _path(root):
    return Path(root) / "gui" / "favorites.sqlite3"


def translated(root, item):
    return item if item.translation else replace(item, translation=quote_translation.lookup(root, item.entry.excerpt))


def read(root, key=None):
    path = _path(root)
    if not path.exists():
        return []
    query = "SELECT id, data FROM favorites"
    if key:
        query += " WHERE id=?"
    rows = []
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=.3)) as db:
            for uid, data in db.execute(query + " ORDER BY rowid DESC", (key,) if key else ()):
                obj = json.loads(data)
                item = Favorite(entry=evidence.Entry(**obj.pop("entry")), **obj)
                if (not eligible(item.entry) or item.key != uid or type(item.revision) is not int
                        or type(item.archived) is not bool or any(not isinstance(v, str) for k, v in obj.items()
                                                                if k not in ("revision", "archived"))):
                    raise ValueError
                rows.append(translated(root, item))
    except (sqlite3.Error, TypeError, KeyError, AttributeError, ValueError) as exc:
        raise ValueError("收藏库无法读取，请检查本机数据目录或备份。") from exc
    return rows


def save(root, item):
    if not eligible(item.entry):
        raise ValueError("仅可收藏可定位的原文。")
    path = _path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = translated(root, replace(item, revision=item.revision + 1,
                                   project=item.project.strip() or NO_PROJECT,
                                   chapter=item.chapter.strip() or UNFILED))
    data = json.dumps(asdict(new), ensure_ascii=False)
    try:
        with closing(sqlite3.connect(path, timeout=.5)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS favorites (id TEXT PRIMARY KEY, rev INTEGER, data TEXT)")
            if item.revision:
                changed = db.execute("UPDATE favorites SET rev=?, data=? WHERE id=? AND rev=?",
                                     (new.revision, data, item.key, item.revision))
            else:
                changed = db.execute("INSERT OR IGNORE INTO favorites VALUES (?, ?, ?)", (item.key, 1, data))
            if changed.rowcount != 1:
                raise ValueError("收藏已在其他窗口改动，请重新打开后编辑。")
    except sqlite3.Error as exc:
        raise ValueError("无法写入收藏，请检查数据目录的权限和可用空间。") from exc
    return new


def markdown(items):
    rows = sorted((i for i in items if not i.archived), key=lambda i: (i.project, i.chapter))
    if not rows:
        raise ValueError("没有可导出的收藏。")
    lines = ["# 证据收藏", "", "> 页码对应精读时的 PDF 版本。AI 参考译文和个人批注均不属于原文。", ""]
    for project, group in groupby(rows, lambda i: i.project):
        lines.extend([f"## {_md(project)}", ""])
        for chapter, section in groupby(group, lambda i: i.chapter):
            lines.extend([f"### {_md(chapter)}", ""])
            for i in section:
                e = i.entry
                lines.extend([f"#### {_md(i.title)}", "", f"**出处**　{_md(i.source)}", "",
                              f"**{_md(e.title)}**　{_md(e.value)}", "", "**原文**", "", "> " + _md(e.excerpt), ""])
                if i.translation:
                    lines.extend(["**AI 参考译文**", "", "> " + _md(i.translation), ""])
                if i.note.strip():
                    lines.extend(["**个人批注**", ""])
                    lines.extend("> " + _md(line) for line in i.note.splitlines())
                    lines.append("")
    return "\n".join(lines)


def export(path, items):
    dest = Path(path)
    if dest.suffix.lower() != ".md":
        dest = Path(str(dest) + ".md")
    text = markdown(items)
    with dest.open("x", encoding="utf-8") as f:
        f.write(text)
    return dest
