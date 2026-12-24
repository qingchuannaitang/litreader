"""History regression tests, including exact version selection with the real desktop window."""
import json
import sys
from pathlib import Path

import pytest

from litreader.gui import history, runner


def save(root, n, **fields):
    folder = root / "jobs" / "simulated"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"receipt-{n:06d}.json"
    receipt = dict(status=history.DONE, finished=f"2026-11-{1+n%28:02d}T14:08:20",
                   paper=dict(title_zh="步行速度研究", title_en="Walking speed", author_last="Lin", first_author="Lin Wei",
                              year=2022, item_key="AAAA1111", attachment_key="PDF00001"),
                   identity=dict(parent_key="AAAA1111", attachment_key="PDF00001", pdf_sha256=f"{n:064x}"),
                   project=dict(project_title="步行干预", project_id="a", project_version=n),
                   topic=dict(folder="康复"))
    receipt.update(fields)
    path.write_text(json.dumps(receipt, ensure_ascii=False), "utf-8")
    return path


def complete(root, n):
    note = root / f"note{n}.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(f"# 步行速度研究 · 版本 {n}\n\n正文", "utf-8")
    ev = root / f"ev{n}.md"
    ev.write_text(f"## 逐字核对通过的事实（原始值）\n| sample_size_total | {n} | Count {n} | b2 | "
                  f"[p{n}](zotero://open-pdf/library/items/PDF00001?page={n}) |", "utf-8")
    return save(root, n, note=str(note), evidence=str(ev))


def test_all_runs_persist_and_completed_version_pinned(tmp_path):
    complete(tmp_path, 1)
    complete(tmp_path, 2)
    save(tmp_path, 3, status="STOPPED", stopped_at="parse")
    save(tmp_path, 4, status="CANCELLED", stopped_at="estimate")
    rows, skipped = history.read(tmp_path)
    assert skipped == 0 and len(rows) == 4
    group, = history.groups(rows)
    assert [r["project_version"] for r in group.timeline()] == [2, 4, 3, 1]
    assert len(history.groups(rows, "wei WALK 康复", "2022", "id:a", history.DONE)[0].runs) == 2
    assert history.groups(rows, year="2026") == []  # Reading year is not publication year.
    assert history.groups(rows, "AAAA1111", status="STOPPED")[0].preferred["stopped_at"] == "parse"
    assert history.groups(rows, "步行干预", status="CANCELLED")[0].preferred["stopped_at"] == "estimate"


def test_all_receipts_even_beyond_recent_limit(tmp_path):
    for i in range(501):
        save(tmp_path, i)
    assert len(runner.recent_receipts(tmp_path, limit=500)) == 500
    rows, _ = history.read(tmp_path)
    assert len(rows) == 501 and any(r["project_version"] == 0 for r in rows)


def test_legacy_metadata_and_missing_notes(tmp_path):
    note = tmp_path / "legacy.md"
    note.write_text('---\n中文标题: "早期研究"\n英文标题: "Early study"\n作者: "Chen 等"\n年份: "2020"\n'
                    'litreader:\n  parent_item_key: "AAAA1111"\n---\n正文', "utf-8")
    save(tmp_path, 1, note=str(note), paper={}, identity={}, topic="康复")
    save(tmp_path, 2, note=str(tmp_path / "missing.md"))
    rows, _ = history.read(tmp_path)
    assert len(history.groups(rows)) == 1
    assert history.groups(rows, "early 陈", year="2020") == []
    assert history.groups(rows, "early Chen 康复", year="2020")[0].preferred["note"] == str(note)
    assert not history.available(rows[0]["note"])


def test_project_rename_and_same_name_do_not_mix_projects(tmp_path):
    save(tmp_path, 1, project={"project_title": "旧名", "project_id": "a"})
    save(tmp_path, 2)
    save(tmp_path, 3, project={"project_title": "步行干预", "project_id": "b"})
    save(tmp_path, 4, project=None)
    rows, _ = history.read(tmp_path)
    options = history.projects(rows)
    assert ("步行干预 · a", "id:a") in options and ("步行干预 · b", "id:b") in options
    assert len(history.groups(rows, project="id:a")[0].runs) == 2
    assert len(history.groups(rows, project="none")[0].runs) == 1


def test_separate_libraries_and_unassigned_runs(tmp_path):
    save(tmp_path, 1)
    save(tmp_path, 2, identity=dict(library="other", parent_key="AAAA1111"))
    for n in (3, 4):
        save(tmp_path, n, status="CANCELLED", query="walking", paper={}, identity={})
    rows, _ = history.read(tmp_path)
    assert len(history.groups(rows)) == 4


def test_bad_receipts_are_skipped_and_counted(tmp_path):
    save(tmp_path, 1, project={"project_title": ["not text"]})
    save(tmp_path, 2, identity=[])
    valid = save(tmp_path, 3)
    (valid.parent / "receipt-bad.json").write_bytes(b"{oops")
    rows, skipped = history.read(tmp_path)
    assert skipped == 3 and len(rows) == 1
    assert history.read(tmp_path / "absent") == ([], 0)


@pytest.fixture
def app():
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def wait(app):
    from PySide6.QtCore import QThreadPool
    assert QThreadPool.globalInstance().waitForDone(5000)
    for _ in range(4):
        app.processEvents()


def action(panel, index, text):
    from PySide6.QtWidgets import QPushButton
    return next(b for b in panel.cards.itemAt(index).widget().findChildren(QPushButton) if b.text() == text)


def test_open_specific_history_version_in_main_window(tmp_path, app):
    sys.path.insert(0, str(Path(__file__).parent))
    import gui_fakes
    from litreader.gui.app import MainWindow
    from litreader.gui.compare_dialog import CompareDialog
    cfg, kw, _ = gui_fakes.environment(tmp_path)
    first = complete(cfg.data_dir, 1)
    complete(cfg.data_dir, 2)
    save(cfg.data_dir, 3, status="CANCELLED", reason="取消")
    save(cfg.data_dir, 4, paper=dict(title_zh="另一篇", item_key="BBBB2222", year="2024"), identity={})
    before = {p: p.read_bytes() for p in cfg.data_dir.rglob("*") if p.is_file()}
    win = MainWindow(cfg=cfg, run_kwargs=kw, data_dir=tmp_path / "prefs", check_updates=False)
    win.show()
    h = win.history
    try:
        assert not h.rows
        win.nav["history"].click()
        wait(app)
        assert len(h.groups) == 2 and h.refresh_btn.isEnabled()
        h.search.setText("walking")
        h.year.setCurrentText("2022")
        h.project.setCurrentText("步行干预")
        assert len(h.runs) == 3 and h.runs[0]["project_version"] == 2
        action(h, 2, "笔记预览").click()
        app.processEvents()
        assert win.stack.currentWidget() is win.result and win.result.drawer_open()
        assert win.result.target["receipt"] == str(first)
        assert "版本 1" in win.result.preview.toPlainText()
        win.nav["history"].click()
        assert h.search.text() == "walking" and h.year.currentText() == "2022"
        action(h, 2, "证据卡片").click()
        assert win.result.drawer.ev_card.entries["facts"][0].value == "1"
        win.nav["history"].click()
        action(h, 2, "用此版对比").click()
        app.processEvents()
        dlg = h.findChild(CompareDialog)
        assert dlg.selected[0]["receipt"] == str(first)
        dlg.accept()
        h.status.buttons["CANCELLED"].click()
        assert len(h.runs) == 1
        action(h, 0, "用量").click()
        assert win.result.target["status"] == "CANCELLED" and win.result.tabs.current() == "usage"
        win.nav["history"].click()
        h.reset_btn.click()
        assert len(h.groups) == 2
        assert all(p.read_bytes() == contents for p, contents in before.items())
    finally:
        win.close()


def test_refresh_paging_and_missing_file_actions(app, tmp_path):
    from types import SimpleNamespace
    from litreader.gui.history_page import HistoryPage
    h = HistoryPage(lambda url: None)
    h.resize(770, 680)
    h.show()
    try:
        for i in range(9):
            save(tmp_path, i, note=str(tmp_path / "missing.md"))
        h.activate(SimpleNamespace(data_dir=tmp_path))
        wait(app)
        assert not action(h, 0, "笔记预览").isEnabled() and not action(h, 0, "证据卡片").isEnabled()
        h.next.click()
        assert h.counter.text() == "2 / 2" and not h.next.isEnabled()
        h._loaded(h.ticket - 1, [], 0)
        assert len(h.rows) == 9
        h.search.setText("no_such_item")
        assert not h.groups and not h.runs
        complete(tmp_path, 10)
        h.refresh_btn.click()
        wait(app)
        h.reset_btn.click()
        assert len(h.runs) == 10 and h.page == 0 and action(h, 0, "证据卡片").isEnabled()
    finally:
        h.close()
