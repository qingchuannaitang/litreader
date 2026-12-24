"""Select completed readings, compare their archived facts and inspect a source without losing the table."""
from __future__ import annotations

import re
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFileDialog, QFrame, QGridLayout, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QScrollArea, QStackedWidget,
                               QVBoxLayout, QWidget)

from . import comparison as model
from .evidence_panel import EvidencePanel, plain
from .widgets import ElidedLabel, Segmented, button, card, clear, hrow, label, pill, sep


def cell_label(text, role):
    # Never let an unbreakable field or value push its column out from under the fixed header.
    # Breaks are display-only. Full values stay intact in the source view and export.
    display = re.sub(r"[^\s\u3400-\u9fff]{9,}", lambda m: "\u200b".join(
        m[0][i:i+6] for i in range(0, len(m[0]), 6)), text)
    w = plain(display, role)
    if text != display:
        w.setTextInteractionFlags(Qt.NoTextInteraction)
        w.setToolTip("<qt>" + escape(text) + "</qt>")
    return w


class CompareDialog(QDialog):
    def __init__(self, recent, current, cfg, opener, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("多篇论文对比")
        self.setObjectName("Page")
        self.setMinimumWidth(760)
        self.resize(1080, 740)
        self.rows = model.candidates(recent, current)
        self.stack = QStackedWidget()
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.addWidget(self.stack)
        self._picker()
        self._matrix()
        page = QWidget()
        box = QVBoxLayout(page)
        self.source_title = plain("", "h2")
        box.addLayout(hrow(button("‹ 返回对比表", "link", self._back), self.source_title, stretch_at=1, spacing=20))
        self.source = EvidencePanel(opener)
        box.addWidget(self.source, 1)
        self.stack.addWidget(page)
        if current and self.rows and self.rows[0].get("evidence") == current.get("evidence"):
            self.list.item(0).setSelected(True)
        self._filter()
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)

    def _picker(self):
        page, box = card(margins=(24, 20, 24, 18), spacing=14, shadow=False)
        self.stack.addWidget(page)
        box.addLayout(hrow(label("多篇论文对比", "title_lg"), pill("本地对比", "ok"), None,
                           button("关闭", "small", self.close)))
        box.addWidget(label("选择 2–5 篇论文，点击条目选中或取消。每篇保留一次有证据档案的成功精读。", "muted"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索中英文题名、作者、年份或主题文件夹")
        self.search.setClearButtonEnabled(True)
        self.picker_view = Segmented([("all", "全部论文", None), ("selected", "已选论文", None)])
        box.addLayout(hrow(self.search, self.picker_view, stretch_at=0))
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.MultiSelection)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideRight)
        self.index = []
        for r in self.rows:
            row = r["row"]
            meta = "  ·  ".join(str(row[k]) for k in ("meta", "topic", "date") if row.get(k))
            item = QListWidgetItem(f"{row['title']}\n{meta}", self.list)
            item.setToolTip("<qt>" + escape(row["title"]) + "</qt>")
            paper = r.get("paper") or {}
            self.index.append(" ".join((item.text(), paper.get("title_en") or "",
                                        paper.get("first_author") or "")).casefold())
        box.addWidget(self.list, 1)
        self.hint = plain("", "sub")
        box.addWidget(self.hint)
        self.count = label("", "strong")
        self.start = button("生成对比表", "primary", self._compare)
        box.addLayout(hrow(self.count, button("清空选择", "link", self.list.clearSelection), None, self.start))
        self.list.itemSelectionChanged.connect(self._filter)
        self.search.textChanged.connect(self._filter)
        self.picker_view.changed.connect(self._filter)

    def _filter(self):
        self.selected = []
        terms = self.search.text().casefold().split()
        only = self.picker_view.current() == "selected"
        visible = 0
        for i, text in enumerate(self.index):
            item = self.list.item(i)
            if item.isSelected():
                self.selected.append(self.rows[i])
            show = (not only or item.isSelected()) and all(t in text for t in terms)
            item.setHidden(not show)
            visible += show
        n = len(self.selected)
        self.count.setText(f"已选 {n} 篇")
        self.start.setEnabled(2 <= n <= model.LIMIT)
        if n > model.LIMIT:
            msg = f"最多对比 {model.LIMIT} 篇，请取消选择 {n - model.LIMIT} 篇。"
        elif len(self.rows) < 2:
            msg = "可用论文不足两篇。请先完成其他论文的精读并保留证据档案。"
        elif not visible:
            msg = "当前没有匹配项，试试其他关键词或切换到全部论文。"
        else:
            msg = f"显示 {visible} 篇 · 筛选时保留已选论文。对比只读取本地摘录。"
        self.hint.setText(msg)

    def _matrix(self):
        page = QWidget()
        self.stack.addWidget(page)
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)
        self.summary = pill("", "acc")
        self.export = button("导出 Markdown", "primary", self._save)
        box.addLayout(hrow(label("多篇论文对比", "title_lg"), self.summary, None,
                           button("重新选篇", None, self._back), self.export))
        self.scope = Segmented([("all", "全部字段", None), ("shared", "各篇都有", None)])
        self.scope.changed.connect(self._render)
        box.addLayout(hrow(self.scope, None, label("点击页码查看证据卡片　·　— 表示无对应摘录", "sub", wrap=False)))
        frame, body = card(margins=(18, 16, 18, 10), spacing=10, shadow=False)
        box.addWidget(frame, 1)
        self.header = QGridLayout()
        body.addLayout(self.header)
        body.addWidget(sep())
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(True)
        content = QWidget()
        content.setObjectName("ComparisonRows")
        self.scroll.setWidget(content)
        self.scroll.verticalScrollBar().rangeChanged.connect(self._align_header)
        rows = QVBoxLayout(content)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        self.grid = QGridLayout()
        rows.addLayout(self.grid)
        rows.addStretch()
        body.addWidget(self.scroll, 1)
        self.status = plain("", "sub")
        box.addWidget(self.status)

    def _align_header(self, low, high):
        margin = self.scroll.verticalScrollBar().sizeHint().width() if high > low else 0
        self.header.setContentsMargins(0, 0, margin, 0)

    def _compare(self):
        try:
            self.papers = model.compare(self.selected)
        except ValueError as exc:
            self.hint.setText(str(exc))
            return
        self.scope.set_current("all")
        self._render()
        self.stack.setCurrentIndex(1)

    def _render(self):
        self.names = model.fields(self.papers, self.scope.current() == "shared")
        self.summary.setText(f"{len(self.papers)} 篇论文 · {len(self.names)} 项")
        self.export.setEnabled(bool(self.names))
        self.status.setText("对比保留原始值。请核对各篇的人群、单位与时间点。导出仅包含当前显示的字段及来源。"
                            if self.names else "这些论文没有共同字段。切换到「全部字段」查看各篇摘录。")
        self.grid.setContentsMargins(0, 0, 0, 0)
        for layout in (self.header, self.grid):
            clear(layout)
            layout.setHorizontalSpacing(16)
            layout.setVerticalSpacing(8)
            layout.setColumnMinimumWidth(0, 116)
            for col in range(1, model.LIMIT + 1):
                layout.setColumnStretch(col, int(col <= len(self.papers)))
        self.header.addWidget(label("对比项", "th"), 0, 0)
        for col, paper in enumerate(self.papers, 1):
            head = QVBoxLayout()
            head.setSpacing(6)
            for text, role in ((paper.row["title"], "sec"), (paper.row.get("meta"), "sub")):
                line = ElidedLabel("", role)
                line.setTextFormat(Qt.PlainText)
                line.set_text(text)
                line.setToolTip("<qt>" + escape(text or "") + "</qt>")
                head.addWidget(line)
            self.header.addLayout(head, 0, col)
        for i, name in enumerate(self.names):
            field = cell_label(name, "fieldv_b")
            field.setFixedWidth(116)
            self.grid.addWidget(field, i * 2, 0, Qt.AlignTop)
            for col, paper in enumerate(self.papers, 1):
                entries = paper.cells.get(name)
                if not entries:
                    self.grid.addWidget(label("—", "muted"), i * 2, col, Qt.AlignTop)
                    continue
                cell = QVBoxLayout()
                cell.setSpacing(4)
                for entry in entries:
                    cell.addWidget(cell_label(entry.value, "fieldv"))
                    ref = button(f"第 {entry.page} 页 ↗", "link",
                                 lambda _=False, p=paper, e=entry: self._source(p, e))
                    ref.setAutoDefault(False)
                    ref.setAccessibleName(f"{name} · {paper.row['title']} · 第 {entry.page} 页 · {entry.block}")
                    cell.addWidget(ref, 0, Qt.AlignLeft)
                cell.addStretch()
                self.grid.addLayout(cell, i * 2, col)
            self.grid.addWidget(sep(), i * 2 + 1, 0, 1, len(self.papers) + 1)
        self.scroll.verticalScrollBar().setValue(0)

    def _source(self, paper, entry):
        self.source_title.setText(paper.row["title"])
        self.source.load(paper.receipt, self.cfg, focus=entry)
        self.stack.setCurrentIndex(2)

    def _back(self):
        self.stack.setCurrentIndex(self.stack.currentIndex() - 1)

    def reject(self):
        if self.stack.currentIndex():
            self._back()
        else:
            super().reject()

    def _save(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出当前对比表", "论文对比.md", "Markdown (*.md)",
                                               options=QFileDialog.DontConfirmOverwrite)
        if not path:
            return
        try:
            target = model.save(path, self.papers, self.names, getattr(self.cfg, "data_dir", None))
            self.status.setText(f"已导出到 {target}")
        except FileExistsError:
            self.status.setText("同名文件已存在，未覆盖。请换一个文件名。")
        except (OSError, ValueError):
            self.status.setText("未能导出，请检查保存位置和写入权限。")
