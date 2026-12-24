"""Browse archived facts, unresolved questions and the existing evidence summary."""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, QTimer, QThreadPool, Signal, Slot
from PySide6.QtWidgets import (QApplication, QFrame, QLineEdit, QMessageBox, QScrollArea, QStackedWidget,
                               QVBoxLayout, QWidget)

from ..analysis import quote_translation as quotes
from . import evidence
from .favorite_editor import FavoriteButton
from .widgets import Segmented, button, card, clear, hrow, label, pill

PAGE = 8


def plain(text, role):
    w = label(text, role, selectable=True)
    w.setTextFormat(Qt.PlainText)
    w.setText(text)
    w.setMinimumWidth(0)
    return w


def check_page(owner, ticket, entry, receipt, folder):
    """Hash the local attachment asynchronously for both card and cross-paper links."""
    def check():
        from shiboken6 import isValid
        url, msg = evidence.checked_url(entry, receipt, folder)
        if isValid(owner):
            owner.checked.emit(ticket, entry, url, msg)
    QThreadPool.globalInstance().start(check)


def open_verified(opener, entry, url, msg):
    if not url:
        return msg
    ok = opener(QUrl(url))
    return "无法启动 Zotero，请检查安装。" if ok is False else f"已请求 Zotero 打开第 {entry.page} 页。"


class EvidencePanel(QWidget):
    translated = Signal(object, str, str)
    checked = Signal(int, object, object, str)

    def __init__(self, opener):
        super().__init__()
        self.opener = opener
        self._ticket = 0
        self._running = set()
        self._translation_rows = {}
        self.translated.connect(self._translated, Qt.QueuedConnection)
        self.checked.connect(self._verified, Qt.QueuedConnection)
        self.entries = {"facts": [], "pending": []}
        self.receipt = None
        self.index = 0
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 8)
        v.setSpacing(10)
        self.tabs = Segmented([("facts", "原文摘录", None), ("pending", "待复核", None),
                               ("stats", "统计", None)], "facts")
        self.archive = button("打开证据档案", "link", self.open_archive)
        v.addLayout(hrow(self.tabs, None, self.archive))
        self.stack = QStackedWidget()
        v.addWidget(self.stack, 1)
        listing = QWidget()
        col = QVBoxLayout(listing)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("搜索字段、数值或原文片段")
        self.total = label("", "sub", wrap=False)
        col.addLayout(hrow(self.search, self.total, stretch_at=0))
        self.notice = plain("", "sub")
        col.addWidget(self.notice)
        self.scroll, self.cards = self._scroll()
        col.addWidget(self.scroll, 1)
        self.back = button("上一页", "link", lambda: self._page(-1))
        self.forward = button("下一页", "link", lambda: self._page(1))
        self.page_label = label("", "sub", wrap=False)
        col.addLayout(hrow(None, self.back, self.page_label, self.forward, None, spacing=20))
        self.stack.addWidget(listing)
        stats, self.stats = self._scroll()
        self.stack.addWidget(stats)
        self.tabs.changed.connect(self._switch)
        self.search.textChanged.connect(self._refresh)

    @staticmethod
    def _scroll():
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(2, 4, 8, 4)
        layout.setSpacing(10)
        area.setWidget(content)
        return area, layout

    def load(self, receipt, cfg, *, focus=None):
        self.receipt = receipt
        self.cfg = cfg
        self.zotero_dir = getattr(cfg, "zotero_data_dir", None)
        # Comparison shows the exact entry captured in the table, even if the archive changes later.
        facts, pending, self.message = evidence.load(receipt) if focus is None else ([focus], [], "")
        self.tabs.setVisible(focus is None)
        self.search.setVisible(focus is None)
        self.total.setVisible(focus is None)
        self.entries = {"facts": facts, "pending": pending}
        self.tabs.buttons["facts"].setText(f"原文摘录 {len(facts)}")
        self.tabs.buttons["pending"].setText(f"待复核 {len(pending)}")
        self.archive.setVisible(bool(receipt.get("evidence")))
        key = "facts" if facts else "pending" if pending else "stats"
        self.tabs.set_current(key)
        self.search.clear()
        self._switch(key)

    def open_archive(self):
        path = self.receipt.get("evidence")
        if isinstance(path, str) and path.lower().endswith(".md"):
            self.opener(QUrl.fromLocalFile(path))

    def _switch(self, key):
        self.stack.setCurrentIndex(1 if key == "stats" else 0)
        self._refresh()

    def _refresh(self):
        self.index = 0
        self._page(0)

    def _page(self, delta):
        self._ticket += 1
        self._translation_rows.clear()
        clear(self.cards)
        key = self.tabs.current()
        if key == "stats":
            return
        facts = key == "facts"
        self.notice.setText("摘录来自精读时的证据档案。跳转前会核对本地 PDF 版本。" if facts else
                            "这些问题尚待核实，引用前请核对原文。")
        rows = [x for x in self.entries[key] if x.matches(self.search.text())]
        pages = max(1, (len(rows) + PAGE - 1) // PAGE)
        self.index = max(0, min(self.index + delta, pages - 1))
        self.total.setText(f"{len(rows)} 条")
        start = self.index * PAGE
        for x in rows[start:start + PAGE]:
            self.cards.addWidget(self._entry(x))
        if not rows:
            msg = "没有匹配的条目，试试其他关键词。" if self.search.text() else (
                self.message or ("没有可定位的原文摘录。" if facts else "没有待复核项。"))
            self.cards.addWidget(label(msg, "muted"))
        self.cards.addStretch()
        for w in (self.back, self.forward, self.page_label):
            w.setVisible(pages > 1)
        self.back.setEnabled(self.index > 0)
        self.forward.setEnabled(self.index + 1 < pages)
        self.page_label.setText(f"{self.index + 1} / {pages}")
        self.scroll.verticalScrollBar().setValue(0)

    def _entry(self, entry):
        frame, box = card(margins=(16, 14, 16, 12), spacing=8, shadow=False)
        badge = pill("已核对原文", "ok") if entry.page else pill("待复核", "trial")
        box.addLayout(hrow(plain(entry.title, "sec"), badge, stretch_at=0))
        if entry.value:
            box.addWidget(plain(entry.value, "title_lg"))
        box.addWidget(plain(entry.excerpt, "fieldv"))
        if entry.page:
            if quotes.eligible(entry.excerpt):
                self._translation_row(box, entry.excerpt)
            jump = button(f"在 Zotero 打开第 {entry.page} 页 ↗", "link", lambda: self._jump(entry))
            copy = button("复制原文", "link")
            copy.clicked.connect(lambda: self._copy(entry, copy))
            box.addLayout(hrow(jump, label(f"原文块 {entry.block}", "sub", wrap=False), None, copy,
                                FavoriteButton(self.cfg, self.receipt, entry)))
        return frame

    def _translation_row(self, box, quote):
        key = (getattr(self.cfg, "data_dir", None), quote)
        tag = pill("AI 参考译文")
        text = plain("", "fieldv")
        action = button("翻译成中文", "link", lambda: self._request_translation(key))
        box.addLayout(hrow(action, tag, text, stretch_at=2))
        self._translation_rows.setdefault(key, []).append((tag, text, action))
        self._display(key, quotes.lookup(*key))

    def _display(self, key, zh):
        for tag, text, action in self._translation_rows.get(key, []):
            tag.setVisible(bool(zh))
            text.setText(zh)
            action.setVisible(not zh)
            action.setEnabled(key not in self._running)
            action.setText("翻译中…" if key in self._running else "翻译成中文")

    def _request_translation(self, key):
        if key in self._running or key not in self._translation_rows:
            return
        cached = quotes.lookup(*key)
        if cached:
            self._display(key, cached)
            return
        llm = getattr(self.cfg, "llm", None)
        if not llm or not llm.stations.get("extract"):
            self.notice.setText("请先在模型设置中配置文本模型。")
            return
        role = "judge" if self.cfg.translate_role == "judge" and llm.stations.get("judge") else "extract"
        provider = llm.chain(role)[0]
        prompt = (f"仅将这条引文发送至 {self.cfg.slot_label(provider.id)}，译文会缓存在本机。"
                  "本次可能单独计费，费用不计入原精读记录。继续翻译吗？")
        if QMessageBox.question(self, "翻译引文", prompt, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) != QMessageBox.Yes:
            return
        self._running.add(key)
        self._display(key, "")

        def work():
            from shiboken6 import isValid
            zh = ""
            try:
                zh = quotes.translate(key[1], provider)
                if not zh:
                    msg = "译文未通过格式、数字或缩写检查，已保留原文。"
                elif not quotes.store(*key, zh):
                    msg = "译文仅本次可见，未能写入本机缓存。"
                else:
                    msg = "译文已保存到本机，引用时请核对原文。"
            except Exception:  # Do not expose provider responses or credentials.
                msg = "翻译失败，请检查网络或模型设置后重试。"
            if isValid(self):
                self.translated.emit(key, zh, msg)

        QThreadPool.globalInstance().start(work)

    @Slot(object, str, str)
    def _translated(self, key, zh, message):
        self._running.discard(key)
        if key in self._translation_rows:
            self._display(key, zh)
            self.notice.setText(message)

    def _copy(self, entry, btn):
        QApplication.clipboard().setText(entry.excerpt)
        btn.setText("已复制")
        QTimer.singleShot(1500, btn, lambda: btn.setText("复制原文"))

    def _jump(self, entry):
        self._ticket += 1
        self.notice.setText("正在核对 PDF 版本…")
        check_page(self, self._ticket, entry, self.receipt, self.zotero_dir)

    def hideEvent(self, event):
        self._ticket += 1
        super().hideEvent(event)

    @Slot(int, object, object, str)
    def _verified(self, ticket, entry, url, msg):
        if ticket != self._ticket or not self.isVisible():
            return
        self.notice.setText(open_verified(self.opener, entry, url, msg))
