"""The GUI owns scheduling. Only a user action or a successful preceding paper starts work."""
from __future__ import annotations

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtWidgets import QDialog, QMessageBox, QPlainTextEdit, QVBoxLayout

from .batch import Batch, RETRY, cost
from .flow_steps import STEPS
from .widgets import button, hrow, label


def confirm_batch(parent, commands):
    dlg = QDialog(parent)
    dlg.setWindowTitle("确认批量精读")
    dlg.resize(590, 415)
    layout = QVBoxLayout(dlg)
    layout.setContentsMargins(24, 22, 24, 22)
    layout.setSpacing(14)
    layout.addWidget(label(f"按顺序精读 {len(commands)} 篇", "title_lg"))
    preview = QPlainTextEdit()
    preview.setReadOnly(True)
    preview.setPlainText("\n\n".join(f"{i:02}　{cmd}" for i, cmd in enumerate(commands, 1)))
    layout.addWidget(preview, 1)
    if len(set(commands)) != len(commands):
        layout.addWidget(label("包含相同指令，将按不同任务分别处理，可能重复计费。", "warn"))
    layout.addWidget(label("清单保存在本机。正文费用逐篇确认，取消或出错后暂停，未开始的论文会保留在任务中心。", "muted"))
    layout.addLayout(hrow(None, button("返回修改", "small", dlg.reject), button("开始第一篇", "primary", dlg.accept)))
    return dlg.exec() == QDialog.Accepted


class BatchController:
    def __init__(self, window):
        self.win = window
        self.batch = self.lock = None
        self.auto = False
        self.error = self.progress = ""
        self.timer = QTimer(window)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.advance)
        window.tasks.action.connect(self.action)
        window.flow.batch_link.clicked.connect(lambda: window.go("tasks"))
        self.reload()

    @property
    def busy(self):
        return self.auto or bool(self.batch and self.batch.active)

    def reload(self):
        self.batch = None
        self.error = ""
        if self.win.cfg:
            try:
                self.batch = Batch.load(self.win.cfg.data_dir)
            except (OSError, ValueError, KeyError, IndexError, AttributeError, TypeError, OverflowError):
                self.error = "上次任务清单无法读取，已保留原文件。仍可从精读历史库查看回执。"
        self.refresh()

    def refresh(self):
        b = self.batch
        todo = sum(t.state not in ("done", "skipped") for t in b.tasks) if b else 0
        self.win.nav["tasks"].setText("  任务中心" + (f"  ·  {todo}" if todo else ""))
        if self.win.stack.currentWidget() is self.win.tasks:
            self.win.tasks.render(b, auto=self.auto, progress=self.progress, error=self.error)

    def acquire(self):
        # A second window must not dispatch a stale copy of this queue.
        folder = self.win.cfg.data_dir / "gui"
        folder.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(folder / "batch.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            raise OSError("另一个窗口正在处理这份清单")
        self.lock = lock
        latest = max((folder / "batches").glob("*.json"), default=None)
        if self.batch and (latest != self.batch.path or self.batch.path.read_bytes() != self.batch.original):
            raise OSError("其他窗口已更新清单，请重新查看")
        if latest and not self.batch and not self.error:
            raise OSError("其他窗口已更新清单，请重新查看")

    def release(self):
        if self.lock:
            self.lock.unlock()
            self.lock = None

    def storage_error(self, exc):
        self.auto = False
        self.timer.stop()
        self.release()
        self.reload()
        self.error = f"批量任务已暂停，无法更新清单。{exc}"
        self.win.go("tasks")

    def start(self, cmds, confirm=None):
        w = self.win
        cmds = [c.strip() for c in cmds if c.strip()]
        if not cmds or len(cmds) > 10:
            return False
        if w.running or self.busy:
            w.go("flow")
            return False
        if len(cmds) == 1:
            return w.start_run(cmds[0])
        if not w.cfg or w.cfg_error:
            w.go("settings")
            return False
        if self.batch and not self.batch.finished:
            w.go("tasks")
            QMessageBox.information(w, "还有未完成的批次", "请先完成或跳过剩余任务。主页已保留刚才的输入。")
            return False
        if not (confirm() if confirm else confirm_batch(w, cmds)):
            return False
        try:
            self.acquire()
            batch = Batch(w.cfg.data_dir, cmds)
            batch.save()
            self.batch, self.error = batch, ""
        except OSError as exc:
            self.storage_error(exc)
            return False
        self.auto = True
        self.advance()
        return True

    def advance(self):
        if not self.auto:
            return
        if self.win.running:
            self.timer.start(50)
            return
        self.launch(self.batch.waiting[0])

    def launch(self, task, resume=None):
        b, w = self.batch, self.win
        if resume is None and task.state in RETRY:
            resume = task.summary(b.data_dir, resume=True)
        try:
            b.begin(task)
        except (OSError, ValueError) as exc:
            self.storage_error(exc)
            return
        self.progress = "正在连接 Zotero"
        if not w.start_run(task.command, batch_item=task, resume_from=resume):
            self.after({"status": "error", "message": "启动失败，请核对配置。"})
            return
        pos = b.tasks.index(task) + 1
        w.flow.batch_link.setText(f"任务中心  ·  {pos}/{len(b.tasks)}")
        w.flow.append(f"批量精读：第 {pos} / {len(b.tasks)} 篇")
        self.refresh()

    def resume_history(self, run):
        if self.batch and run.get("batch_task"):
            task = next((t for t in self.batch.tasks if t.id == run["batch_task"]), None)
            if task:
                if task.state in RETRY:
                    self.action("retry", task.id, run)
                else:
                    self.win.go("tasks")
                return
        self.win.start_run(run["command"], resume_from=run)

    def action(self, op, key="", resume=None):
        w, b = self.win, self.batch
        if op in ("home", "history", "flow"):
            w.go(op)
            return
        if not b:
            return
        task = next((t for t in b.tasks if t.id == key), None)
        if op == "note" and task:
            run = task.summary(b.data_dir)
            if run:
                w._open_history(run, "note")
            else:
                QMessageBox.information(w, "无法读取回执", "请从精读历史库检查该篇记录。")
        elif op == "pause":
            self.auto = False
            self.timer.stop()
            if not b.active:
                self.release()
            self.refresh()
        elif op == "auto" and b.active:
            self.auto = True
            self.refresh()
        elif self.busy or w.running:
            w.go("flow")
        elif (op == "continue" and b.waiting) or (task and op in ("retry", "up", "down", "skip", "restore")):
            if op == "retry" and task.state == "interrupted":
                if QMessageBox.question(w, "核对上次写入", "上次写入状态不明，请先确认没有已完成的笔记。仍要重试吗？",
                                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return
            try:
                self.acquire()
                self.error = ""
                if op == "continue":
                    self.auto = True
                    self.advance()
                elif op == "retry" and task.state in RETRY:
                    self.launch(task, resume)
                else:
                    b.change(task, op)
                    self.release()
                    self.refresh()
            except (OSError, ValueError) as exc:
                self.storage_error(exc)

    def event(self, event):
        if not self.batch or not self.batch.active:
            return
        if event.type not in ("decision_request", "stage", "progress", "decision_response"):
            return
        i = self.win.flow.tracker.index()
        text = f"第 {i+1} / {len(STEPS)} 步　{STEPS[i][1]}"
        if event.type == "decision_request":
            text += "　·　等待你确认"
        elif event.type == "progress":
            text += f"　{event.get('done')} / {event.get('total')}"
        self.progress = text
        if self.win.tasks.live:
            self.win.tasks.live.setText(text)

    def after(self, result):
        b = self.batch
        if not b or not b.active:
            return
        task = b.active
        try:
            task.record(b.data_dir, result)
            b.save()
        except (OSError, ValueError) as exc:
            self.storage_error(exc)
            return
        if task.state == "done" and self.auto and b.waiting:
            self.timer.start(50)
        else:
            self.auto = False
            self.release()
            flow = self.win.flow
            state = "结束" if b.finished else "暂停"
            flow.append(f"批量精读{state}：完成 {b.done} / {len(b.tasks)} 篇，合计实际费用（已知部分）{cost(b.tasks)}")
            if task.state in RETRY:
                flow._set_rerun(True)
                flow.next_btn.setText("返回任务中心")
                flow.next_btn.setToolTip("查看中断原因、单篇重试或继续其他论文")
                flow.next_btn.setEnabled(True)
        self.refresh()
