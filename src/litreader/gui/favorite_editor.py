"""Editing a favorite never edits the source evidence."""
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QDialog, QPlainTextEdit, QPushButton, QVBoxLayout

from . import favorites as model
from .widgets import button, hrow, label


def choice(value, names):
    box = QComboBox()
    box.setEditable(True)
    box.setInsertPolicy(QComboBox.NoInsert)
    box.addItems(sorted(names | {value}))
    box.setCurrentText(value)
    box.setMinimumWidth(150)
    box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    return box


class Editor(QDialog):
    def __init__(self, parent, root, item, rows):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.root, self.item = root, item
        self.setWindowTitle("证据收藏与批注")
        self.resize(600, 490)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(10)
        v.addWidget(label("编辑收藏" if item.revision else "收藏证据", "sec"))
        self.preview = QPlainTextEdit()
        self.preview.setProperty("role", "annotation")
        self.preview.setReadOnly(True)
        text = f"{item.title}　·　第 {item.entry.page} 页\n\n原文　{item.entry.excerpt}"
        if item.translation:
            text += "\n\nAI 参考译文　" + item.translation
        self.preview.setPlainText(text)
        v.addWidget(self.preview, 1)
        self.project = choice(item.project, {i.project for i in rows} | {model.NO_PROJECT})
        self.chapter = choice(item.chapter, {i.chapter for i in rows} |
                              {model.UNFILED, "研究背景", "研究方法", "主要结果", "讨论", "研究局限"})
        for box, name in ((self.project, "课题"), (self.chapter, "综述章节")):
            box.setAccessibleName(name)
            box.setToolTip("选择已有名称，或直接输入新名称")
            caption = label(name, "strong", wrap=False)
            caption.setFixedWidth(60)
            v.addLayout(hrow(caption, box, stretch_at=1))
        v.addWidget(label("个人批注", "strong"))
        self.note = QPlainTextEdit()
        self.note.setProperty("role", "annotation")
        self.note.setPlainText(item.note)
        self.note.setPlaceholderText("写下自己的判断、疑问或引用思路（可选）")
        v.addWidget(self.note, 1)
        self.status = label("仅保存在本机，课题和章节可直接输入。", "sub")
        self.submit = button("恢复收藏" if item.archived else "保存", "primary", self.save)
        self.submit.setDefault(True)
        v.addLayout(hrow(self.status, button("取消", "small", self.reject), self.submit, stretch_at=0))
        self.note.setFocus()

    def save(self):
        item = replace(self.item, project=self.project.currentText(), chapter=self.chapter.currentText(),
                       note=self.note.toPlainText(), archived=False)
        try:
            self.item = model.save(self.root, item)
        except (ValueError, OSError) as e:
            self.status.setText(str(e) if isinstance(e, ValueError) else "请检查数据目录的写入权限。")
            return
        self.accept()


class FavoriteButton(QPushButton):
    def __init__(self, cfg, run, entry):
        super().__init__("收藏")
        self.setProperty("role", "link")
        self.setCursor(Qt.PointingHandCursor)
        self.root = getattr(cfg, "data_dir", None)
        self.run, self.entry = run, entry
        self.clicked.connect(self.edit)
        if not self.root or not model.eligible(entry):
            self.hide()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        try:
            self.item = model.snapshot(self.run, self.entry)
            rows = model.read(self.root, self.item.key)
        except (ValueError, OSError, TypeError):
            self.setText("收藏不可用")
            self.setEnabled(False)
            self.setToolTip("请检查本机收藏库与摘录出处。")
            return
        self.setEnabled(True)
        self.setText(("恢复收藏" if rows[0].archived else "已收藏 · 编辑") if rows else "收藏")
        self.setToolTip("保存原文和已有译文，添加个人批注")

    def edit(self):
        try:
            rows = model.read(self.root)
            item = next((i for i in rows if i.key == self.item.key), self.item)
            dlg = Editor(self.window(), self.root, model.translated(self.root, item), rows)
        except (ValueError, OSError):
            self.refresh()
            return
        dlg.accepted.connect(self.refresh)
        dlg.open()
