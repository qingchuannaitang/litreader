"""Searchable reading history. Disk access starts only when the history page is requested."""
from __future__ import annotations

from html import escape

from PySide6.QtCore import QSize, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
                               QScrollArea, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from . import history, theme
from .compare_dialog import CompareDialog
from .evidence_panel import plain
from .widgets import Segmented, button, card, clear, hrow, label, page, pill, sep


class PaperDelegate(QStyledItemDelegate):
    """Paint the visible titles only, including for large archives."""
    def sizeHint(self, option, index):
        return QSize(150, 70)

    def paint(self, painter, option, index):
        painter.save()
        rect = option.rect.adjusted(1, 1, -1, -5)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        if selected or hover:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(theme.c("accent_soft" if selected else "hover")))
            painter.drawRoundedRect(rect, 12, 12)
        title, meta = index.data().split("\n", 1)
        for i, (text, role) in enumerate(((title, "accent" if selected else "text"), (meta, "muted"))):
            font = option.font
            font.setPixelSize(14 if not i else 12)
            font.setBold(not i)
            painter.setFont(font)
            painter.setPen(QColor(theme.c(role)))
            line = rect.adjusted(12, 9 + 22 * i, -12, 0)
            painter.drawText(line, Qt.AlignLeft | Qt.AlignTop,
                             painter.fontMetrics().elidedText(text, Qt.ElideRight, line.width()))
        painter.restore()


class HistoryPage(QWidget):
    open_run = Signal(dict, str)
    resume_run = Signal(dict)
    scanned = Signal(int, object, int)

    def __init__(self, opener):
        super().__init__()
        self.opener = opener
        self.cfg = None
        self.rows, self.groups = [], []
        self.ticket = 0
        self.dirty = True
        self.scanned.connect(self._loaded, Qt.QueuedConnection)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        body, v = page(scroll=False, margins=(24, 18, 24, 22))
        v.setSpacing(14)
        outer.addWidget(body)
        self.summary = label("", "sub", wrap=False)
        self.refresh_btn = button("刷新", "small", self.refresh, icon="refresh-cw")
        v.addLayout(hrow(label("精读历史库", "h1"), self.summary, None, self.refresh_btn))
        filters, f = card(margins=(18, 14, 18, 14), spacing=10, shadow=False)
        v.addWidget(filters)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索题名、作者、课题、主题文件夹或条目编号")
        self.search.setClearButtonEnabled(True)
        self.year, self.project = QComboBox(), QComboBox()
        for box, width in ((self.year, 124), (self.project, 172)):
            box.setFixedWidth(width)
            box.currentIndexChanged.connect(self._filter)
        self.year.setAccessibleName("发表年份")
        self.project.setAccessibleName("关联课题")
        self.search.textChanged.connect(self._filter)
        f.addLayout(hrow(self.search, self.year, self.project, stretch_at=0))
        self.status = Segmented([("", "全部记录", None), (history.DONE, "已完成", None),
                                 ("STOPPED", "已停止", None), ("CANCELLED", "已取消", None)])
        self.status.set_current("")
        self.status.changed.connect(self._filter)
        self.reset_btn = button("清除筛选", "link", self.reset)
        f.addLayout(hrow(self.status, None, self.reset_btn))
        split = QHBoxLayout()
        split.setSpacing(14)
        v.addLayout(split, 1)
        left, ll = card(margins=(10, 14, 10, 10), spacing=8, shadow=False)
        split.addWidget(left, 2)
        self.result_count = label("", "sub", wrap=False)
        ll.addLayout(hrow(label("  论文", "sec"), None, self.result_count))
        self.list = QListWidget()
        self.list.setItemDelegate(PaperDelegate(self.list))
        self.list.setUniformItemSizes(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.currentRowChanged.connect(self._select)
        ll.addWidget(self.list)
        right, detail = card(margins=(18, 16, 18, 12), spacing=8, shadow=False)
        split.addWidget(right, 3)
        self.title = plain("", "h2")
        self.meta = plain("", "sub")
        detail.addWidget(self.title)
        detail.addWidget(self.meta)
        detail.addWidget(sep())
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(True)
        container = QWidget()
        container.setObjectName("HistoryRuns")
        self.cards = QVBoxLayout(container)
        self.cards.setContentsMargins(0, 2, 6, 2)
        self.cards.setSpacing(10)
        self.scroll.setWidget(container)
        detail.addWidget(self.scroll, 1)
        self.prev = button("上一页", "link", lambda: self._timeline(-1))
        self.next = button("下一页", "link", lambda: self._timeline(1))
        self.counter = label("", "sub")
        detail.addLayout(hrow(None, self.prev, self.counter, self.next, None, spacing=16))
        self._loaded(0, [], 0)

    def activate(self, cfg):
        if self.dirty or self.cfg is not cfg:
            self.cfg = cfg
            self.refresh()

    def refresh(self):
        self.ticket += 1
        ticket = self.ticket
        self.dirty = False
        folder = self.cfg.data_dir if self.cfg else None
        if not folder:
            self._loaded(ticket, [], 0)
            return
        self.summary.setText("正在读取本机精读记录…")
        self.refresh_btn.setEnabled(False)

        def work():
            from shiboken6 import isValid
            try:
                rows, skipped = history.read(folder)
            except OSError:
                rows, skipped = None, 0
            if isValid(self):
                self.scanned.emit(ticket, rows, skipped)

        QThreadPool.globalInstance().start(work)

    @Slot(int, object, int)
    def _loaded(self, ticket, rows, skipped):
        if ticket != self.ticket:
            return
        self.refresh_btn.setEnabled(True)
        self.rows = rows or []
        summary = f"共 {len(self.rows)} 条记录" + (f" · 跳过 {skipped} 条不可读记录" if skipped else "")
        self.summary.setText(summary if rows is not None else "读取失败，请检查数据目录后刷新。")
        years = sorted({r["row"]["year"] for r in self.rows if r["row"]["year"]}, reverse=True)
        for box, prompt, values in ((self.year, "发表年份", [(y, y) for y in years]),
                                    (self.project, "全部课题", history.projects(self.rows))):
            old = box.currentData()
            box.blockSignals(True)
            box.clear()
            box.addItem(prompt, "")
            for title, code in values:
                box.addItem(title, code)
            box.setCurrentIndex(max(0, box.findData(old)))
            box.blockSignals(False)
        self._filter()

    def reset(self):
        self.status.set_current("")
        self.search.clear()
        self.year.setCurrentIndex(0)
        self.project.setCurrentIndex(0)
        self._filter()

    def _filter(self):
        old = self.list.currentRow()
        keep = self.groups[old].key if old >= 0 else None
        self.project.setToolTip(escape(self.project.currentText()))
        self.groups = history.groups(self.rows, self.search.text(), self.year.currentData(),
                                     self.project.currentData(), self.status.current())
        self.list.blockSignals(True)
        self.list.clear()
        selected = 0 if self.groups else -1
        for i, group in enumerate(self.groups):
            row = group.preferred["row"]
            sub = " · ".join(s for s in (row["author"], row["year"], f"{len(group.runs)} 条记录") if s)
            title = " ".join(row["title"].split())
            if not row["item_key"] and not group.preferred.get("note"):
                title = "未选定论文 · " + title
            item = QListWidgetItem(f"{title}\n{sub}", self.list)
            item.setToolTip("<qt>" + escape(title) + "</qt>")
            if group.key == keep:
                selected = i
        self.list.setCurrentRow(selected)
        self.list.blockSignals(False)
        self.result_count.setText(f"{len(self.groups)} 组 · {sum(len(g.runs) for g in self.groups)} 条  ")
        self._select(selected)

    def _select(self, index):
        self.runs = []
        self.page = 0
        if index >= 0:
            group = self.groups[index]
            row = group.preferred["row"]
            self.title.setText(row["title"])
            self.meta.setText(row["meta"] or "未记录论文信息")
            self.runs = group.timeline()
        else:
            self.title.setText("没有匹配的记录" if self.rows else "还没有精读记录")
            self.meta.setText("可清除筛选，或试试其他关键词。" if self.rows else
                              "完成精读后，可在这里查找笔记、证据卡片和历次用量。")
        self._timeline(0)

    def _timeline(self, delta):
        per_page = 8
        pages = max(1, (len(self.runs) + per_page - 1) // per_page)
        self.page = max(0, min(self.page + delta, pages - 1))
        clear(self.cards)
        start = self.page * per_page
        for i, run in enumerate(self.runs[start:start + per_page], start):
            self.cards.addWidget(self._card(run, i == 0))
        self.cards.addStretch()
        self.counter.setText(f"{self.page + 1} / {pages}")
        self.prev.setEnabled(self.page > 0)
        self.next.setEnabled(self.page + 1 < pages)
        for w in (self.prev, self.counter, self.next):
            w.setVisible(pages > 1)
        self.scroll.verticalScrollBar().setValue(0)

    def _card(self, run, first):
        frame, v = card("inset", margins=(14, 12, 14, 12), spacing=7, shadow=False)
        done = run["status_code"] == history.DONE
        state = "最近完成 · 置顶" if first and done and len(self.runs) > 1 else run["row"]["status"]
        date = run["when"].replace("T", " ")[:19] or "时间未知"
        v.addLayout(hrow(plain(date, "strong"), None, pill(state, run["row"]["status_kind"])))
        project = "课题　" + (run["project_title"] or run["project_id"] or "未关联")
        if run["project_title"] and run["project_version"]:
            project += f" · v{run['project_version']}"
        v.addWidget(plain(project, "fieldv"))
        info = [run["topic"], run["e_level"]]
        digest = run["identity"].get("pdf_sha256")
        if digest:
            info.append(f"PDF {digest[:8]}")
        if any(info):
            v.addWidget(plain("  ·  ".join(filter(None, info)), "sub"))
        if not done and run["reason"]:
            reason = run["reason"]
            if reason.startswith("all providers failed:"):
                reason = "模型调用失败，请检查网络或模型设置。" + reason.split(":", 1)[1]
            v.addWidget(plain(reason, "sub"))
        note, evidence = history.available(run["note"]), history.available(run["evidence"])
        actions = []
        if done:
            unavailable = [title for title, ok in (("笔记", note), ("证据档案", evidence)) if not ok]
            if unavailable:
                v.addWidget(plain("、".join(unavailable) + "缺失或已移走，可查看其他版本。", "sub"))
            for text, tab, ok in (("笔记预览", "note", note), ("证据卡片", "evidence", evidence)):
                action = button(text, "link", lambda _=False, t=tab: self.open_run.emit(run, t))
                action.setEnabled(ok)
                actions.append(action)
        actions.append(button("用量", "link", lambda: self.open_run.emit(run, "usage")))
        if run.get("can_resume"):
            cp = run["checkpoint"]
            count = sum((cp.get(k) or {}).get("writer", 0) for k in ("saved", "reused"))
            if cp.get("chunks"):
                v.addWidget(plain(f"本次主笔已保存或复用 {count}/{cp['chunks']} 段，续读时重新核验。", "sub"))
            actions.extend([None, button("断点续读", "small", lambda: self.resume_run.emit(run))])
        elif done and evidence:
            actions.extend([None, button("用此版对比", "small", lambda: self._compare(run))])
        else:
            actions.append(None)
        v.addLayout(hrow(*actions, spacing=14))
        return frame

    def _compare(self, run):
        dialog = CompareDialog(self.rows, run, self.cfg, self.opener, self)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.open()
