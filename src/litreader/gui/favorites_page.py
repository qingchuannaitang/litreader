"""Browse, reorganize and export the filtered set of local evidence snapshots."""
from dataclasses import replace

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import QComboBox, QFileDialog, QLineEdit, QVBoxLayout, QWidget

from . import favorites as model
from .evidence_panel import EvidencePanel, check_page, open_verified, plain
from .evidence_search_page import fill, marked
from .favorite_editor import Editor
from .widgets import Segmented, button, card, clear, hrow, label, page, pill

PAGE = 8


class FavoritesPage(QWidget):
    checked = Signal(int, object, object, str)

    def __init__(self, opener):
        super().__init__()
        self.opener = opener
        self.checked.connect(self._verified, Qt.QueuedConnection)
        self.rows, self.filtered = [], []
        self.number = self.ticket = 0
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        body, v = page(scroll=False, margins=(24, 18, 24, 16))
        outer.addWidget(body)
        v.setSpacing(12)
        self.export_btn = button("导出 Markdown", "primary", self.export, "导出符合当前筛选的全部收藏，包括其他页")
        v.addLayout(hrow(label("证据收藏", "h1"), pill("仅本机", "ok"), None,
                         button("刷新", "small", self.refresh, icon="refresh-cw"), self.export_btn))
        box, f = card(margins=(18, 14, 18, 14), spacing=10, shadow=False)
        v.addWidget(box)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索论文、原文、译文或批注")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.project, self.chapter = QComboBox(), QComboBox()
        for combo, name, width in ((self.project, "全部课题", 175), (self.chapter, "全部章节", 142)):
            combo.setAccessibleName(name)
            combo.setFixedWidth(width)
            combo.currentIndexChanged.connect(self.filter)
        f.addLayout(hrow(self.search, self.project, self.chapter, button("重置", "link", self.reset), stretch_at=0))
        self.scope = Segmented([("active", "收藏中", None), ("archived", "已归档", None)], compact=True)
        self.scope.changed.connect(self.filter)
        self.total = label("", "strong", wrap=False)
        f.addLayout(hrow(self.scope, None, self.total))
        self.status = plain("", "sub")
        v.addWidget(self.status)
        self.scroll, self.cards = EvidencePanel._scroll()
        v.addWidget(self.scroll, 1)
        self.prev = button("上一页", "link", lambda: self.render(self.number - 1))
        self.next = button("下一页", "link", lambda: self.render(self.number + 1))
        self.counter = label("", "sub", wrap=False)
        v.addLayout(hrow(None, self.prev, self.counter, self.next, None, spacing=18))

    def activate(self, cfg):
        self.cfg = cfg
        self.root = getattr(cfg, "data_dir", None)
        self.refresh()

    def refresh(self):
        error = ""
        try:
            self.rows = model.read(self.root) if self.root else []
            if not self.root:
                error = "请先配置本机数据目录。"
        except (ValueError, OSError):
            self.rows = []
            error = "收藏库无法读取，请检查数据目录或备份后刷新。"
        fill(self.project, "全部课题", [(p, p) for p in sorted({i.project for i in self.rows})])
        fill(self.chapter, "全部章节", [(c, c) for c in sorted({i.chapter for i in self.rows})])
        self.filter(keep=True)
        if error:
            self.status.setText(error)

    def reset(self):
        self.search.clear()
        self.project.setCurrentIndex(0)
        self.chapter.setCurrentIndex(0)

    def filter(self, *_, keep=False):
        project, chapter = self.project.currentData(), self.chapter.currentData()
        archived = self.scope.current() == "archived"
        self.filtered = [i for i in self.rows if i.archived == archived and (not project or i.project == project)
                         and (not chapter or i.chapter == chapter) and i.matches(self.search.text())]
        self.total.setText(f"{len(self.filtered)} 条证据")
        self.export_btn.setEnabled(bool(self.filtered) and not archived)
        self.render(self.number if keep else 0)

    def render(self, number):
        self.ticket += 1
        archived = self.scope.current() == "archived"
        self.status.setText("归档会保留批注，可随时恢复。" if archived else
                            "按当前筛选导出所有页，按课题和章节分组。跳转前会核对 PDF 版本。")
        clear(self.cards)
        pages = max(1, (len(self.filtered) + PAGE - 1) // PAGE)
        self.number = max(0, min(number, pages - 1))
        start = self.number * PAGE
        for item in self.filtered[start:start + PAGE]:
            self.cards.addWidget(self.card(item))
        if not self.filtered:
            msg = "这里还没有收藏。在「证据搜索」或证据卡片上点击「收藏」，可写下批注并选择综述章节。"
            if self.rows or archived:
                msg = "没有符合条件的记录。可重置筛选或切换收藏状态。"
            self.cards.addWidget(label(msg, "muted"))
        self.cards.addStretch()
        self.counter.setText(f"{self.number + 1} / {pages}")
        self.prev.setEnabled(self.number > 0)
        self.next.setEnabled(self.number + 1 < pages)
        for w in (self.prev, self.counter, self.next):
            w.setVisible(pages > 1)
        self.scroll.verticalScrollBar().setValue(0)

    def card(self, item):
        e = item.entry
        box, v = card(margins=(20, 15, 20, 12), spacing=8, shadow=False)
        v.addWidget(marked(item.title, (), "sec"))
        v.addWidget(marked(item.source, (), "sub"))
        v.addLayout(hrow(pill("归类", "acc"), marked(f"{item.project}　/　{item.chapter}", (), "strong"), stretch_at=1))
        v.addWidget(marked(f"{e.title}　{e.value}", (), "strong"))
        for title, text in (("原文", e.excerpt), ("AI 参考译文", item.translation), ("个人批注", item.note)):
            if text:
                v.addLayout(hrow(pill(title, "acc" if title == "个人批注" else "gray"),
                                 marked(text, (), "fieldv"), stretch_at=1))
        jump = button(f"Zotero 第 {e.page} 页 ↗", "link", lambda: self.jump(item))
        toggle = button("恢复收藏" if item.archived else "归档", "link", lambda: self.toggle(item))
        actions = [] if item.archived else [button("编辑批注与归类", "link", lambda: self.edit(item))]
        v.addLayout(hrow(jump, None, *actions, toggle, spacing=16))
        return box

    def edit(self, item):
        dlg = Editor(self, self.root, item, self.rows)
        dlg.accepted.connect(self.refresh)
        dlg.open()

    def toggle(self, item):
        try:
            model.save(self.root, replace(item, archived=not item.archived))
        except (OSError, ValueError):
            self.status.setText("操作未保存，请刷新后重试。")
            return
        self.refresh()
        self.status.setText("已恢复，可在「收藏中」查看。" if item.archived else "已归档，批注已保留。可到「已归档」恢复。")

    def jump(self, item):
        self.ticket += 1
        self.status.setText("正在核对 PDF 版本…")
        receipt = {"identity": {"attachment_key": item.entry.key, "pdf_sha256": item.pdf}}
        check_page(self, self.ticket, item.entry, receipt, getattr(self.cfg, "zotero_data_dir", None))

    @Slot(int, object, object, str)
    def _verified(self, ticket, entry, url, msg):
        if ticket == self.ticket and self.isVisible():
            self.status.setText(open_verified(self.opener, entry, url, msg))

    def hideEvent(self, event):
        self.ticket += 1
        super().hideEvent(event)

    def export(self):
        rows = self.filtered[:]
        path, _ = QFileDialog.getSaveFileName(self, "导出筛选后的全部收藏", "证据收藏.md", "Markdown (*.md)",
                                              options=QFileDialog.DontConfirmOverwrite)
        if not path:
            return
        try:
            target = model.export(path, rows)
            self.status.setText(f"已导出 {len(rows)} 条证据至 {target.name}")
        except FileExistsError:
            self.status.setText("同名文件已存在，请更换文件名。")
        except (OSError, ValueError):
            self.status.setText("导出失败，请检查目录和写入权限。")
