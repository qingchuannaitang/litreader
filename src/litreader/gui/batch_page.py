"""任务中心 — a single ordered list linked to per-paper flow and receipts."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QProgressBar, QVBoxLayout, QWidget

from .batch import STATES, RETRY, cost
from .widgets import (ElidedLabel, accent_card, button, card, clear, empty_state, hrow, label,
                      page, pill, sep)


class BatchPage(QWidget):
    action = Signal(str, str)

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        body, self.col = page(margins=(30, 19, 30, 30))
        outer.addWidget(body)
        self.live = None

    def _button(self, text, op, task=None, role="small"):
        key = task.id if task else ""
        b = button(text, role, lambda: self.action.emit(op, key))
        b.setObjectName(op)
        return b

    def render(self, batch, *, auto=False, progress="", error=""):
        v = self.col
        clear(v)
        self.live = None
        v.addLayout(hrow(label("任务中心", "h1"), None, self._button("精读历史库", "history", role="link")))
        if error:
            v.addWidget(label(error, "warn"))
        if not batch:
            v.addWidget(empty_state("list-checks", "还没有批量任务",
                        "在主页选择篇数，每行输入一篇论文的精读指令。提交后可在这里查看进度、调整顺序或暂停。",
                        "去主页", lambda: self.action.emit("home", "")))
            v.addStretch(1)
            return
        tasks = batch.tasks
        waiting, active = batch.waiting, batch.active
        skipped = sum(t.state == "skipped" for t in tasks)
        retry = sum(t.state in RETRY for t in tasks)
        total = len(tasks)
        panel, head = accent_card()
        state = ("本篇后暂停" if not auto else "进行中") if active else (
            "本批已结束" if batch.finished else "准备下一篇" if auto else "已暂停")
        top = hrow(label("批量精读", "h2"), pill(state, "ok" if batch.finished else "acc" if auto else "trial"), None)
        if auto:
            top.addWidget(self._button("本篇后暂停" if active else "暂停", "pause"))
        elif active and waiting:
            top.addWidget(self._button("本篇后继续", "auto"))
        elif waiting:
            top.addWidget(self._button("继续待开始的任务" if retry else "继续队列", "continue", role="primary"))
        elif batch.finished:
            top.addWidget(self._button("新建批次", "home", role="primary"))
        head.addLayout(top)
        head.addLayout(hrow(label(f"已完成 {batch.done} / {total} 篇", "title_lg"), None,
                            label("已知费用", "sub", wrap=False), label(cost(tasks), "strong", wrap=False)))
        bar = QProgressBar()
        bar.setRange(0, total)
        bar.setValue(batch.done)
        bar.setTextVisible(False)
        head.addWidget(bar)
        counts = f"待开始 {len(waiting)}　·　待处理 {retry}　·　已跳过 {skipped}"
        head.addWidget(label(counts, "muted"))
        if active:
            self.live = label(progress or "准备精读", "strong", wrap=False)
            head.addLayout(hrow(self.live, None, self._button("返回精读流程", "flow", role="link")))
        elif retry:
            head.addWidget(label("单篇重试后会暂停。继续队列只处理待开始的论文，保留失败和取消记录。", "info"))
        v.addWidget(panel)
        box, rows = card(spacing=13, shadow=False)
        rows.addLayout(hrow(label("任务清单", "h2"), None, label("按顺序处理，每篇单独确认费用", "sub", wrap=False)))
        for n, task in enumerate(tasks, 1):
            rows.addWidget(sep())
            title, tone = STATES[task.state]
            line = hrow(label(f"{n:02}", "sub", wrap=False), pill(title, tone))
            text = QVBoxLayout()
            text.setSpacing(5)
            name = ElidedLabel("", "fieldv_b")
            name.setTextFormat(Qt.PlainText)
            name.set_text(task.title or task.command)
            text.addWidget(name)
            if task.attempts:
                amount = "本篇结束后统计" if task is active and len(task.attempts) == 1 else cost([task])
                info = f"第 {len(task.attempts)} 次　·　{amount}"
                if task.title:
                    info += "　·　" + task.command
                detail = ElidedLabel("", "sub")
                detail.setTextFormat(Qt.PlainText)
                detail.set_text(info)
                text.addWidget(detail)
            line.addLayout(text, 1)
            if task.state == "done":
                line.addWidget(self._button("查看笔记", "note", task, "link"))
            elif task is active:
                line.addWidget(self._button("查看进度", "flow", task, "link"))
            elif not active and not auto:
                if task.state == "queued":
                    if task != waiting[0]:
                        line.addWidget(self._button("上移", "up", task, "link"))
                    if task != waiting[-1]:
                        line.addWidget(self._button("下移", "down", task, "link"))
                if task.state in RETRY:
                    line.addWidget(self._button("单篇重试", "retry", task))
                if task.state == "skipped":
                    line.addWidget(self._button("恢复", "restore", task))
                else:
                    line.addWidget(self._button("跳过", "skip", task))
            rows.addLayout(line)
            if task.reason and task.state in RETRY:
                reason = label("", "sub", selectable=True)
                reason.setTextFormat(Qt.PlainText)
                msg = task.reason
                if msg.startswith("all providers failed:"):
                    msg = "模型调用失败，请核对网络和模型设置。" + msg.split(":", 1)[1]
                reason.setText(msg)
                rows.addWidget(reason)
        v.addWidget(box)
        v.addWidget(label("仅汇总已返回的模型用量与已配置的单价。未定价、未收到完整用量或异常中断的调用需核对服务账单。"
                          "重启后需手动继续，已完成的论文不会重跑。", "sub"))
        v.addStretch(1)
