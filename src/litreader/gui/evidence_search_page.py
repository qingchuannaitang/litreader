"""Cross-paper search. Only an explicit page click can open Zotero."""
from __future__ import annotations

import re
from html import escape

from PySide6.QtCore import Qt, QThreadPool, QTimer, Signal, Slot
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFrame, QLineEdit, QPlainTextEdit,
                               QScrollArea, QVBoxLayout, QWidget)

from . import evidence_search as model, history, theme
from .evidence_panel import check_page, open_verified, plain
from .favorite_editor import FavoriteButton
from .widgets import Segmented, button, card, clear, hrow, label, page, pill

PAGE = 8


def marked(text, terms, role):
    """Highlight on the original string. No markup or resource from an archive is active."""
    spans = sorted(m.span() for term in terms for m in term.finditer(text))
    # Qt labels do not wrap long identifiers. Keep soft breaks out of the source and clipboard.
    breaks = set()
    for token in re.finditer(r"[^\s\u3400-\u9fff]{36,}", text):
        breaks.update(range(token.start() + 18, token.end(), 18))
    if not spans and not breaks:
        return plain(text, role)

    def segment(start, end):
        part = text[start:end] if not breaks else "".join(
            ("\u200b" if i in breaks else "") + text[i] for i in range(start, end))
        return escape(part).replace("\n", "<br>")

    ranges = []
    for start, end in spans:
        if ranges and start <= ranges[-1][1]:
            ranges[-1] = ranges[-1][0], max(end, ranges[-1][1])
        else:
            ranges.append((start, end))
    parts, pos = [], 0
    background, color = theme.c("warn_soft"), theme.c("warn")
    for start, end in ranges:
        parts.append(segment(pos, start))
        parts.append(f'<span style="background-color:{background};color:{color};font-weight:600">' +
                     segment(start, end) + '</span>')
        pos = end
    parts.append(segment(pos, len(text)))
    w = plain("", role)
    w.setTextFormat(Qt.RichText)
    w.setText("<span>" + "".join(parts) + "</span>")
    if breaks:
        w.setTextInteractionFlags(Qt.NoTextInteraction)
        w.setToolTip("<qt>" + escape(text) + "</qt>")
    return w


def fill(box, prompt, items):
    previous = box.currentData()
    box.blockSignals(True)
    box.clear()
    box.addItem(prompt, "")
    for name, key in items:
        box.addItem(name, key)
    box.setCurrentIndex(max(0, box.findData(previous)))
    box.blockSignals(False)


class EvidenceSearchPage(QWidget):
    scanned = Signal(int, object)
    matched = Signal(int, object)
    checked = Signal(int, object, object, str)
    open_hit = Signal(object)

    def __init__(self, opener):
        super().__init__()
        self.cfg, self.opener = None, opener
        self.index = model.Index()
        self.hits, self.issues, self.terms = [], [], []
        self.dirty = True
        self.busy = False
        self.scan_id = self.query_id = self.jump_id = self.number = 0
        self.scanned.connect(self._loaded, Qt.QueuedConnection)
        theme.on_theme(self, lambda _: self._page(0) if self.hits else None)
        self.matched.connect(self._results, Qt.QueuedConnection)
        self.checked.connect(self._verified, Qt.QueuedConnection)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._find)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        body, v = page(scroll=False, margins=(24, 18, 24, 16))
        v.setSpacing(12)
        outer.addWidget(body)
        self.refresh_btn = button("刷新", "small", self.refresh, icon="refresh-cw")
        v.addLayout(hrow(label("证据搜索", "h1"), pill("本机检索", "ok"), None,
                         label("仅搜索已保存的摘录和译文，不调用模型", "sub", wrap=False), self.refresh_btn))

        filters, f = card(margins=(18, 15, 18, 14), spacing=10, shadow=False)
        v.addWidget(filters)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setMaxLength(512)
        self.search.setPlaceholderText("输入原文、译文、字段或数值，空格分隔多个关键词")
        self.search.textChanged.connect(self._schedule)
        self.project, self.year, self.field = QComboBox(), QComboBox(), QComboBox()
        for box, name, width in ((self.project, "全部课题", 168), (self.year, "发表年份", 118),
                                 (self.field, "全部字段", 152)):
            box.setAccessibleName(name)
            box.setFixedWidth(width)
            box.addItem(name, "")
            box.currentIndexChanged.connect(self._schedule)
        f.addLayout(hrow(self.search, self.project, self.year, stretch_at=0))
        self.scope = Segmented([("all", "全部证据", None), ("original", "原文", None),
                                ("translation", "中文译文", None), ("fields", "字段与数值", None)], compact=True)
        self.scope.changed.connect(self._schedule)
        self.version = QComboBox()
        self.version.addItem("全部版本", False)
        self.version.addItem("每篇最近一次", True)
        self.version.setFixedWidth(145)
        self.version.setToolTip("在所选课题和年份中，先选每篇最近完成的精读，再搜索证据。")
        self.version.currentIndexChanged.connect(self._schedule)
        self.reset_btn = button("重置", "link", self.reset)
        f.addLayout(hrow(self.scope, None, self.field, self.version, self.reset_btn, spacing=8))

        self.total = label("", "strong", wrap=False)
        self.details = button("", "link", self._show_issues)
        self.details.hide()
        self.status = plain("", "sub")
        self.hint = ""
        v.addLayout(hrow(self.total, self.status, None, self.details))
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(True)
        content = QWidget()
        self.cards = QVBoxLayout(content)
        self.cards.setContentsMargins(0, 0, 6, 0)
        self.cards.setSpacing(12)
        self.scroll.setWidget(content)
        v.addWidget(self.scroll, 1)
        self.prev = button("上一页", "link", lambda: self._page(-1))
        self.next = button("下一页", "link", lambda: self._page(1))
        self.counter = label("", "sub", wrap=False)
        v.addLayout(hrow(None, self.prev, self.counter, self.next, None, spacing=18))

    def activate(self, cfg):
        if self.dirty or self.cfg is not cfg:
            self.cfg = cfg
            self.refresh()

    def refresh(self):
        self.scan_id += 1
        self.query_id += 1
        self.jump_id += 1
        ticket = self.scan_id
        self.timer.stop()
        self.dirty, self.busy = False, True
        self.refresh_btn.setEnabled(False)
        self.total.setText("正在读取本机证据档案…")
        self.status.clear()
        self.details.hide()
        self.hits = []
        clear(self.cards)
        self._pager(0)
        folder = getattr(self.cfg, "data_dir", None)
        if not folder:
            self._loaded(ticket, model.Index())
            return

        def work():
            from shiboken6 import isValid
            try:
                data = model.scan(folder)
            except (OSError, ValueError, TypeError, AttributeError):
                data = None
            if isValid(self):
                self.scanned.emit(ticket, data)

        QThreadPool.globalInstance().start(work)

    @Slot(int, object)
    def _loaded(self, ticket, index):
        if ticket != self.scan_id:
            return
        self.refresh_btn.setEnabled(True)
        self.index = index or model.Index()
        runs = [v.run for v in self.index.versions]
        fill(self.project, "全部课题", history.projects(runs))
        years = sorted({r["row"]["year"] for r in runs if r["row"]["year"]}, reverse=True)
        fill(self.year, "发表年份", [(y, y) for y in years])
        names = sorted({h.title for v in self.index.versions for h in v.hits})
        fill(self.field, "全部字段", [(name, name) for name in names])
        if index is None:
            self.total.setText("读取失败，请检查数据目录后刷新。")
            self.busy = False
            return
        self._find()

    def reset(self):
        self.search.clear()
        for box in (self.field, self.year, self.project, self.version):
            box.setCurrentIndex(0)
        self.scope.set_current("all")
        self._schedule()

    def _schedule(self, *_):
        self.query_id += 1
        self.jump_id += 1
        if self.refresh_btn.isEnabled():
            self.busy = True
            self.timer.start(120)

    def _find(self):
        self.query_id += 1
        ticket, index = self.query_id, self.index
        for box in (self.project, self.field):
            box.setToolTip("<qt>" + escape(box.currentText()) + "</qt>")
        filters = self.project.currentData(), self.year.currentData(), self.version.currentData()
        scope, name = self.scope.current(), self.field.currentData()
        terms = model.patterns(self.search.text())
        self.total.setText("正在搜索…")
        self.status.clear()
        self.details.hide()

        def work():
            from shiboken6 import isValid
            versions = model.select(index, *filters)
            hits, count = model.search(versions, terms, scope, name)
            issues = [v for v in versions if v.issue]
            if isValid(self):
                self.matched.emit(ticket, (hits, count, issues, terms, scope))

        QThreadPool.globalInstance().start(work)

    @Slot(int, object)
    def _results(self, ticket, result):
        if ticket != self.query_id:
            return
        self.hits, count, self.issues, self.terms, self.mode = result
        self.busy = False
        self.total.setText(f"{count} 篇论文　·　{len(self.hits)} 条证据")
        self.hint = "每篇先显示一条" if count > 1 and count < len(self.hits) else ""
        n = len(self.issues) + self.index.skipped
        self.details.setText(f"{n} 条记录未收录　查看原因")
        self.details.setVisible(n > 0)
        self.number = 0
        self._page(0)

    def _show_issues(self):
        dlg = QDialog(self)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.setWindowTitle("未收录的精读记录")
        dlg.resize(610, 390)
        v = QVBoxLayout(dlg)
        lines = [f"《{x.run['row']['title']}》　{x.source}\n{x.issue}" for x in self.issues]
        if self.index.skipped:
            lines.append(f"另有 {self.index.skipped} 份回执不可读，无法确定课题或年份。")
        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText("\n\n".join(lines))
        v.addWidget(text)
        v.addWidget(button("关闭", "small", dlg.accept), 0, Qt.AlignRight)
        dlg.open()

    def _pager(self, pages):
        self.counter.setText(f"{self.number + 1} / {pages}")
        self.prev.setEnabled(self.number > 0)
        self.next.setEnabled(self.number + 1 < pages)
        for w in (self.prev, self.counter, self.next):
            w.setVisible(pages > 1)

    def _page(self, delta):
        self.jump_id += 1
        self.status.setText(self.hint)
        clear(self.cards)
        pages = max(1, (len(self.hits) + PAGE - 1) // PAGE)
        self.number = max(0, min(pages - 1, self.number + delta))
        self._pager(pages)
        start = self.number * PAGE
        if not self.hits:
            box, col = card(shadow=False)
            if not self.index.versions:
                msg = "还没有已完成的精读。完成精读后，可在这里搜索证据档案中的原文摘录。"
            elif self.mode == "translation":
                msg = "未找到匹配的本机参考译文。可切换到原文搜索，搜索不会自动翻译。"
            else:
                msg = "未找到匹配的证据。试试减少关键词或重置筛选。未收录的档案和待复核项不参与搜索。"
            col.addWidget(label(msg, "muted"))
            self.cards.addWidget(box)
        for hit in self.hits[start:start + PAGE]:
            self.cards.addWidget(self._card(hit))
        self.cards.addStretch()
        self.scroll.verticalScrollBar().setValue(0)

    def _card(self, hit):
        entry, run = hit.entry, hit.version.run
        frame, v = card(margins=(20, 15, 20, 14), spacing=8, shadow=False)

        def terms(mode):
            return self.terms if self.mode in ("all", mode) else ()

        v.addWidget(marked(run["row"]["title"], (), "sec"))
        v.addWidget(marked("　·　".join(filter(None, (run["row"]["meta"], hit.version.source))), (), "sub"))
        tag = pill("", "acc")
        tag.setTextFormat(Qt.PlainText)
        tag.setText(hit.title)
        tag.setToolTip("<qt>" + escape(entry.field) + "</qt>")
        tag.setMaximumWidth(220)
        tag.setWordWrap(True)
        v.addLayout(hrow(tag, marked(entry.value, terms("fields"), "strong"), stretch_at=1))
        field_terms = terms("fields")
        if any(t.search(entry.field) and not t.search(hit.title) for t in field_terms):
            v.addWidget(marked(entry.field, field_terms, "sub"))
        v.addWidget(marked(entry.excerpt, terms("original"), "fieldv"))
        if hit.translation:
            v.addLayout(hrow(pill("AI 参考译文"), marked(hit.translation, terms("translation"), "fieldv"), stretch_at=1))
        jump = button(f"Zotero 第 {entry.page} 页 ↗", "link", lambda: self._jump(hit))
        copy = button("复制原文", "link")
        copy.clicked.connect(lambda: self._copy(hit, copy))
        source = button("查看证据卡片", "link", lambda: self.open_hit.emit(hit))
        v.addLayout(hrow(jump, label(f"原文块 {entry.block}", "sub", wrap=False), None, copy,
                         FavoriteButton(self.cfg, run, entry), source, spacing=14))
        return frame

    def _copy(self, hit, button):
        QApplication.clipboard().setText(hit.entry.excerpt)
        button.setText("已复制")
        QTimer.singleShot(1500, button, lambda: button.setText("复制原文"))

    def _jump(self, hit):
        self.jump_id += 1
        self.status.setText("正在核对 PDF 版本…")
        check_page(self, self.jump_id, hit.entry, hit.version.run, getattr(self.cfg, "zotero_data_dir", None))

    @Slot(int, object, object, str)
    def _verified(self, ticket, entry, url, msg):
        if ticket == self.jump_id and self.isVisible():
            self.status.setText(open_verified(self.opener, entry, url, msg))

    def hideEvent(self, event):
        self.jump_id += 1
        self.status.setText(self.hint)
        super().hideEvent(event)
