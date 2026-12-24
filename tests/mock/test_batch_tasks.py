"""Batch lifecycle in a real offscreen Qt window, with only local fake transports."""
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtWidgets import QApplication, QPushButton, QMessageBox
from PySide6.QtCore import QTimer, QEvent

sys.path.insert(0, str(Path(__file__).parent))
import gui_fakes
from test_gui import spin, TEXT
from litreader.gui.app import MainWindow
from litreader.gui.batch import Batch, cost
from litreader.gui import history


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-never-save")
    monkeypatch.setenv("MINERU_API_TOKEN", "fake-token")
    app = QApplication.instance() or QApplication([])
    calls = []
    cfg, kw, miner = gui_fakes.environment(tmp_path, llm={"calls": calls})
    windows = []

    def create():
        w = MainWindow(cfg=cfg, run_kwargs=kw, check_updates=False)
        w.show()
        windows.append(w)
        return w

    yield app, create, calls, miner, cfg, kw
    for win in windows:
        if win.running:
            win.batches.action("pause")
            win.cancel_run()
            spin(app, lambda: not win.running)
        win.close()
        win.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def answer_until(app, w, until=None, *, stop_at=1):
    seen = []
    count = 0
    def ready():
        nonlocal count
        req = w.flow.req
        if req:
            kind = req["kind"]
            if kind == until:
                count += 1
                if count == stop_at:
                    return True
            seen.append(kind)
            w.flow._answer({"candidate": "1", "cost": "y", "confirm": "y"}.get(kind, ""))
            w.flow.req = None
        return not w.batches.busy and not w.running
    spin(app, ready, 8)
    if until:
        assert w.flow.req and w.flow.req["kind"] == until, w.flow.log.toPlainText()[-300:]
    return seen


def cancel_at(app, w, kind, key, stop_at=1):
    answer_until(app, w, kind, stop_at=stop_at)
    w.flow._answer(key)
    spin(app, lambda: not w.running and not w.batches.busy)


def click(w, op, index=0):
    QApplication.processEvents()
    buttons = [b for b in w.tasks.findChildren(QPushButton, op) if b.isVisible()]
    assert len(buttons) > index, (op, [b.text() for b in w.tasks.findChildren(QPushButton) if b.isVisible()])
    buttons[index].click()


def states(w):
    return [t.state for t in w.batches.batch.tasks]


def test_cancel_second_restart_skip_continue_and_open_note(env):
    app, create, calls, miner, cfg, kw = env
    w = create()
    assert w.start_batch([TEXT]*3, confirm=lambda: True)
    cancel_at(app, w, "cost", "n", 2)
    assert states(w) == ["done", "cancelled", "queued"]
    batch = w.batches.batch
    assert len({t.id for t in batch.tasks}) == 3
    saved_text = batch.path.read_text("utf-8")
    assert "fake-never-save" not in saved_text and "fake-token" not in saved_text
    first = batch.tasks[0].summary(cfg.data_dir)
    before = Path(first["note"]).read_bytes()
    stamp = len(calls), len(miner.calls)
    w.close()
    w = create()
    w.nav["tasks"].click()
    app.processEvents()
    assert states(w) == ["done", "cancelled", "queued"]
    assert not w.running and stamp == (len(calls), len(miner.calls))
    click(w, "skip")
    assert states(w) == ["done", "skipped", "queued"]
    click(w, "continue")
    assert answer_until(app, w).count("cost") == 1
    assert states(w) == ["done", "skipped", "done"]
    assert Path(first["note"]).read_bytes() == before
    w.nav["tasks"].click()
    click(w, "note")
    assert w.result.r["note"] == first["note"]
    assert len(history.read(cfg.data_dir)[0]) == 3


def test_pause_after_paper_reorder_and_resume(env):
    app, create, calls, miner, cfg, kw = env
    w = create()
    commands = [TEXT + str(n) for n in (1, 2, 3)]
    w.start_batch(commands, confirm=lambda: True)
    answer_until(app, w, "cost")
    w.flow.batch_link.click()
    assert "确认" in w.tasks.live.text()
    click(w, "pause")
    click(w, "flow")
    answer_until(app, w)
    assert states(w) == ["done", "queued", "queued"]
    w.nav["tasks"].click()
    click(w, "down")
    click(w, "skip")
    click(w, "restore")
    assert [t.command for t in Batch.load(cfg.data_dir).waiting] == commands[:0:-1]
    click(w, "continue")
    assert answer_until(app, w).count("cost") == 2
    assert states(w) == ["done"]*3


def test_retry_cancelled_topic_uses_checkpoint_and_cost_once(env):
    app, create, calls, miner, cfg, kw = env
    w = create()
    w.start_batch([TEXT]*2, confirm=lambda: True)
    cancel_at(app, w, "topic_folder", "q")
    b = w.batches.batch
    t = b.tasks[0]
    assert t.state == "cancelled"
    first = t.attempts[0]
    assert first.amount > 0 and not first.unknown and t.summary(cfg.data_dir)["can_resume"]
    paid = (len(calls), len(miner.calls))
    w.flow.next_btn.click()
    click(w, "retry")
    answer_until(app, w, "cost")
    assert w.flow.req["data"]["resume"]
    answer_until(app, w)
    assert states(w) == ["done", "queued"]
    assert paid == (len(calls), len(miner.calls))
    assert len(t.attempts) == 2 and t.attempts[1].amount == 0
    assert t.attempts[1].id != first.id
    for _ in range(2):
        saved = Batch.load(cfg.data_dir)
        assert sum(a.amount for a in saved.tasks[0].attempts) == first.amount
        assert saved.tasks[0].summary(cfg.data_dir)["checkpoint"]["resumed"]


def test_server_failure_retry_alone_from_history(env):
    app, create, calls, miner, cfg, kw = env
    normal = kw["llm_tx"]
    def fail(url, headers, body, timeout):
        if "图表清单" in json.loads(body)["messages"][-1]["content"]:
            return 503, b""
        return normal(url, headers, body, timeout)
    kw["llm_tx"] = fail
    w = create()
    w.start_batch([TEXT]*2, confirm=lambda: True)
    answer_until(app, w)
    assert states(w) == ["failed", "queued"]
    task = w.batches.batch.tasks[0]
    assert task.attempts[0].amount > 0 and "待核实" in cost([task])
    w.run_kwargs["llm_tx"] = normal
    w.history.resume_run.emit(task.summary(cfg.data_dir))
    answer_until(app, w)
    assert states(w) == ["done", "queued"]
    assert len(task.attempts) == 2


def test_confirm_decline_keeps_all_input(env):
    app, create, calls, miner, cfg, kw = env
    w = create()
    w.home.count.setCurrentIndex(1)
    w.home.input.setText(TEXT + "\n" + TEXT)
    QTimer.singleShot(30, lambda: QApplication.activeModalWidget().reject())
    w.home._submit()
    assert w.home.input.text() == TEXT + "\n" + TEXT
    assert not w.batches.batch and not calls and not miner.calls


def test_cancel_final_item_preserves_previous_results(env):
    app, create, calls, miner, cfg, kw = env
    w = create()
    w.start_batch([TEXT]*2, confirm=lambda: True)
    cancel_at(app, w, "cost", "n", 2)
    assert states(w) == ["done", "cancelled"]
    assert not w.batches.batch.finished
    w.nav["tasks"].click()
    click(w, "skip")
    assert w.batches.batch.finished


def test_closing_while_waiting_stops_without_advancing(env, monkeypatch):
    app, create, calls, miner, cfg, kw = env
    w = create()
    w.start_batch([TEXT]*3, confirm=lambda: True)
    answer_until(app, w, "cost")
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    w.close()
    spin(app, lambda: not w.isVisible() and not w.running)
    recovered = create()
    assert states(recovered) == ["cancelled", "queued", "queued"]
    assert not recovered.running and not calls and not miner.calls
    assert not recovered.batches.lock


def test_retry_rejects_wrong_candidate_even_before_first_checkpoint(env):
    app, create, calls, miner, cfg, kw = env
    w = create()
    w.start_batch([TEXT]*2, confirm=lambda: True)
    cancel_at(app, w, "cost", "n")
    w.go("tasks")
    click(w, "retry")
    answer_until(app, w, "candidate")
    w.flow._answer("2")
    spin(app, lambda: not w.running and not w.batches.busy)
    assert states(w) == ["failed", "queued"]
    assert "PDF 版本" in w.batches.batch.tasks[0].reason and not miner.calls and not calls


def test_skipping_failed_task_and_continuing_never_auto_retries(env, monkeypatch):
    app, create, calls, miner, cfg, kw = env
    w = create()
    w.start_batch([TEXT]*2, confirm=lambda: True)
    cancel_at(app, w, "cost", "n")
    w.go("tasks")
    click(w, "skip")
    click(w, "restore")
    assert states(w) == ["cancelled", "queued"]
    monkeypatch.setattr(QMessageBox, "information", lambda *args: None)
    assert not w.start_batch(["精读 X", "精读 Y"], confirm=lambda: True)
    click(w, "continue")
    assert answer_until(app, w).count("cost") == 1
    assert states(w) == ["cancelled", "done"]
    assert len(w.batches.batch.tasks[0].attempts) == 1


def test_crash_before_or_after_receipt(tmp_path):
    b = Batch(tmp_path, [TEXT, TEXT])
    t = b.tasks[0]
    b.begin(t)
    assert Batch.load(tmp_path).tasks[0].state == "interrupted"
    a = t.attempts[0]
    p = tmp_path / "jobs" / "paper" / f"receipt-20261219T100000-{a.id}.json"
    p.parent.mkdir(parents=True)
    rec = dict(command=TEXT, batch_task=b.tasks[1].id, batch_attempt=a.id, status="DRY_RUN_COMPLETE",
               actual={"writer": {"cost": 0.4, "priced": True}, "judge": {"cost": 0, "priced": False}})
    p.write_text(json.dumps(rec), "utf-8")
    assert Batch.load(tmp_path).tasks[0].state == "interrupted"
    rec["batch_task"] = t.id
    p.write_text(json.dumps(rec), "utf-8")
    saved = Batch.load(tmp_path)
    assert saved.done == 1 and saved.waiting[0].id == b.tasks[1].id
    assert "0.400" in cost(saved.tasks) and "待核实" in cost(saved.tasks)
    with pytest.raises(ValueError):
        saved.begin(saved.tasks[0])


def test_stale_window_cannot_dispatch_same_work(tmp_path):
    b = Batch(tmp_path, [TEXT, TEXT])
    b.save()
    other = Batch.load(tmp_path)
    b.begin(b.tasks[0])
    with pytest.raises(OSError):
        other.begin(other.tasks[1])
    assert Batch.load(tmp_path).waiting[0].id == b.tasks[1].id


def test_corrupt_state_not_dispatched(env):
    app, create, calls, miner, cfg, kw = env
    b = Batch(cfg.data_dir, [TEXT, TEXT])
    b.save()
    b.path.write_text("{broken", "utf-8")
    w = create()
    w.nav["tasks"].click()
    assert w.batches.error and not w.running and b.path.read_text("utf-8") == "{broken"
    assert not calls and not miner.calls
