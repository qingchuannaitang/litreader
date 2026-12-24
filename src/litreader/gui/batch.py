"""Durable, serial batches. Recovery only reads state and matching per-attempt receipts."""
from __future__ import annotations

import json
import math
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from ..estimate import fmt_cost
from . import runner

STATES = {"queued": ("待开始", "gray"), "running": ("精读中", "acc"), "done": ("已完成", "ok"),
          "skipped": ("已跳过", "gray"), "failed": ("已停止", "stop"), "cancelled": ("已取消", "trial"),
          "interrupted": ("待核实", "trial")}
RETRY = {"failed", "cancelled", "interrupted"}
ID = re.compile("[0-9a-f]{32}")


def new_id():
    return uuid.uuid4().hex


@dataclass
class Attempt:
    id: str = field(default_factory=new_id)
    receipt: str = ""
    amount: float = 0
    unknown: bool = True


@dataclass
class Task:
    command: str
    id: str = field(default_factory=new_id)
    state: str = "queued"
    reason: str = ""
    title: str = ""
    skipped_from: str = ""
    attempts: list[Attempt] = field(default_factory=list)

    def record(self, data_dir, result=None):
        """Reconcile exactly one attempt. A crash after the receipt write is still a success."""
        a = self.attempts[-1]
        self.state = "interrupted"
        self.reason = "上次未正常结束，请先核对历史库与笔记，再决定是否重试。"
        paths = list((Path(data_dir) / "jobs").glob(f"*/receipt-*-{a.id}.json"))
        if not paths and result and result.get("status") in ("cancelled", "error"):
            self.state = "cancelled" if result.get("status") == "cancelled" else "failed"
            self.reason = result.get("message") or "没有收到精读回执，请核对历史库。"
            return
        if len(paths) != 1:
            return
        p = paths[0]
        try:
            rec = json.loads(p.read_text("utf-8"))
            if (rec["batch_task"] != self.id or rec["batch_attempt"] != a.id
                    or rec["command"] != self.command):
                return
            state = {"DRY_RUN_COMPLETE": "done", "CANCELLED": "cancelled", "STOPPED": "failed"}[rec["status"]]
            actual = list((rec.get("actual") or {}).values())
            amount = sum(float(row.get("cost") or 0) for row in actual)
            if not math.isfinite(amount) or amount < 0:
                return
            unknown = any(not row.get("priced") or row.get("usage_unknown") or row.get("cost") is None
                          for row in actual)
            title = (rec.get("paper") or {}).get("title_zh") or (rec.get("paper") or {}).get("title_en")
            a.receipt, a.amount = str(p.relative_to(data_dir)), amount
            a.unknown = unknown or state == "failed"
            self.title = str(title or self.title)
            if state == "failed" and rec.get("stopped_at") == "write":
                self.reason = "上次在写入时中断，请先核对笔记和历史库。"
            else:
                self.state, self.reason = state, str(rec.get("reason") or "")
        except (ValueError, KeyError, AttributeError, TypeError, OSError, OverflowError):
            return

    def summary(self, data_dir, resume=False):
        selected = None
        for attempt in reversed(self.attempts):
            if not attempt.receipt:
                continue
            path = Path(data_dir) / attempt.receipt
            try:
                run = runner._summary(path)
                if run["batch_task"] != self.id or run["batch_attempt"] != attempt.id:
                    continue
                if not resume or run["can_resume"]:
                    return run
                # A cancellation before the cost decision may have an identity but no checkpoint.
                if selected is None and run.get("query") and run["identity"].get("pdf_sha256"):
                    selected = run
            except (ValueError, AttributeError, TypeError, OSError):
                continue
        return selected


def cost(tasks):
    attempts = [a for t in tasks for a in (t.attempts[:-1] if t.state == "running" else t.attempts)]
    unknown = sum(a.unknown for a in attempts)
    amount = sum(a.amount for a in attempts)
    if not attempts:
        return "—"
    if unknown and not amount:
        return "待核实"
    return fmt_cost(amount) + (f" + {unknown} 次待核实" if unknown else "")


class Batch:
    def __init__(self, data_dir, commands):
        self.data_dir = Path(data_dir)
        self.folder = self.data_dir / "gui" / "batches"
        self.path = self.folder / (datetime.now().strftime("%Y%m%d%H%M%S%f") + "-" + new_id() + ".json")
        self.tasks = [Task(cmd) for cmd in commands]
        self.original = None

    @property
    def active(self):
        return next((t for t in self.tasks if t.state == "running"), None)

    @property
    def waiting(self):
        return [t for t in self.tasks if t.state == "queued"]

    @property
    def done(self):
        return sum(t.state == "done" for t in self.tasks)

    @property
    def finished(self):
        return all(t.state in ("done", "skipped") for t in self.tasks)

    def begin(self, task):
        if self.active or task not in self.tasks or task.state not in RETRY | {"queued"}:
            raise ValueError("任务状态已变化")
        task.attempts.append(Attempt())
        task.state, task.reason = "running", ""
        self.save()

    def change(self, task, op):
        if self.active or task not in self.tasks:
            raise ValueError("请在暂停后调整清单")
        if op == "skip" and task.state in RETRY | {"queued"}:
            task.skipped_from, task.state = task.state, "skipped"
        elif op == "restore" and task.state == "skipped":
            task.state, task.skipped_from = task.skipped_from, ""
        elif op in ("up", "down") and task in self.waiting:
            index = self.waiting.index(task) + (-1 if op == "up" else 1)
            if not 0 <= index < len(self.waiting):
                return
            i, j = self.tasks.index(task), self.tasks.index(self.waiting[index])
            self.tasks[i], self.tasks[j] = self.tasks[j], self.tasks[i]
        else:
            raise ValueError("任务状态已变化")
        self.save()

    def save(self):
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.original is not None and self.path.read_bytes() != self.original:
            raise OSError("其他窗口已更新批次，请重新打开任务中心")
        raw = json.dumps({"version": 1, "tasks": [asdict(t) for t in self.tasks]}, ensure_ascii=False).encode()
        temp = self.path.with_suffix("." + new_id() + ".tmp")
        with temp.open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, self.path)
        self.original = raw

    @classmethod
    def load(cls, data_dir):
        batch = cls(data_dir, [])
        path = max(batch.folder.glob("*.json"), default=None)
        if path is None:
            return None
        batch.path = path
        batch.original = path.read_bytes()
        doc = json.loads(batch.original)
        if doc["version"] != 1 or not 1 <= len(doc["tasks"]) <= 10:
            raise ValueError("批次版本或篇数无效")
        seen = set()
        for row in doc["tasks"]:
            if not {"id", "state", "attempts", "command"} <= row.keys():
                raise ValueError("任务记录不完整")
            task = Task(**row)
            if (not isinstance(task.command, str) or not task.command.strip() or task.state not in STATES
                    or not isinstance(task.reason, str) or not isinstance(task.title, str)):
                raise ValueError("任务内容无效")
            if task.state == "skipped" and task.skipped_from not in RETRY | {"queued"}:
                raise ValueError("跳过前的任务状态无效")
            if (task.state == "queued" and task.attempts or
                    task.state not in ("queued", "skipped") and not task.attempts or
                    any("id" not in a for a in task.attempts)):
                raise ValueError("运行记录不完整")
            task.attempts = [Attempt(**a) for a in task.attempts]
            for obj in [task, *task.attempts]:
                if not ID.fullmatch(obj.id) or obj.id in seen:
                    raise ValueError("任务编号无效")
                seen.add(obj.id)
            for a in task.attempts:
                if (not math.isfinite(a.amount) or a.amount < 0 or not isinstance(a.unknown, bool)
                        or not isinstance(a.receipt, str) or a.receipt and not re.fullmatch(
                            r"jobs[/\\][\w-]+[/\\]receipt-\d+T\d+-" + a.id + r"\.json", a.receipt)):
                    raise ValueError("回执记录无效")
            if task.state == "running":
                task.record(data_dir)
            batch.tasks.append(task)
        return batch
