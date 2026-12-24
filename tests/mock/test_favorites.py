"""Favorite snapshots and UI actions over synthetic, isolated data."""
import html
import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import test_evidence_search as S
from test_evidence_search import EN, ZH, press, settle, ui
from litreader.gui import evidence, favorites as f, runner


def sample(root):
    path = S.put(root, 1, S.line())
    run = runner._summary(path)
    entry = evidence.load(run)[0][0]
    item = f.snapshot(run, entry)
    assert item == f.snapshot(json.loads(path.read_text("utf-8")), entry)
    return item


def test_local_only_snapshot_survives_missing_sources_and_late_translation(tmp_path, monkeypatch):
    item = sample(tmp_path)
    assert not f.read(tmp_path) and not f._path(tmp_path).exists()
    def fail(*args):
        pytest.fail("unexpected model request")
    monkeypatch.setattr(S.qt, "translate", fail)
    files = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    saved = f.save(tmp_path, replace(item, note="两行\n批注"))
    assert all(p.read_bytes() == data for p, data in files.items())
    assert not saved.translation
    assert S.qt.store(tmp_path, EN, ZH)
    current, = f.read(tmp_path, saved.key)
    assert current.translation == ZH
    saved = f.save(tmp_path, replace(current, chapter="章节一", project="课题二"))
    monkeypatch.setattr(S.qt, "lookup", fail)
    monkeypatch.setattr(evidence, "load", fail)
    assert f.read(tmp_path) == [saved]
    assert saved.matches("课题二 改善 批注 MCI") and saved.key == item.key


def test_concurrent_edits_and_version_identity(tmp_path):
    item = sample(tmp_path)
    old = f.save(tmp_path, item)
    new = f.save(tmp_path, replace(old, note="first"))
    for stale in (old, item):
        with pytest.raises(ValueError, match="其他窗口"):
            f.save(tmp_path, replace(stale, note="second"))
    assert f.read(tmp_path) == [new]
    for change in (dict(pdf="a"*64), dict(when="2026"), dict(library="other"),
                   dict(entry=replace(item.entry, page=7))):
        f.save(tmp_path, replace(item, **change))
    assert len(f.read(tmp_path)) == 5


def test_reject_pending_unknown_and_mismatched_attachment(tmp_path):
    item = sample(tmp_path)
    for change in (dict(page=None), dict(value="UNKNOWN"), dict(block=""), dict(key="ABCD1234")):
        with pytest.raises(ValueError):
            f.snapshot({"identity": {"attachment_key": item.entry.key}}, replace(item.entry, **change))
    assert not f._path(tmp_path).exists()


def test_group_export_plain_sources_and_existing_file_protection(tmp_path):
    item = replace(sample(tmp_path), project="A", chapter="甲", translation=ZH, note="边界\n![[file]]<img>")
    other = replace(item, chapter="乙", title="另一项研究", note="", translation="")
    md = f.export(tmp_path / "证据", [item, other, replace(item, project="B"),
                                     replace(item, project="C", archived=True)])
    text = md.read_text("utf-8")
    assert md.suffix == ".md" and text.count("## A\n") == 1 and "## B\n" in text and "## C\n" not in text
    assert text.count("### 乙") == 1 and text.count("### 甲") == 2
    assert EN in html.unescape(text) and ZH in html.unescape(text)
    assert "边界\n> " in text and "<img>" not in text and "[[" not in text
    assert "精读时第 3 页" in text and "PDF00001" in text and "b3" in text and "Lin 2024" in text
    assert str(tmp_path) not in text and "zotero://" not in text
    with pytest.raises(FileExistsError):
        f.export(md, [other])
    assert md.read_text("utf-8") == text
    with pytest.raises(ValueError):
        f.export(tmp_path / "empty", [replace(item, archived=True)])


def test_unreadable_database_not_reset(tmp_path):
    item = sample(tmp_path)
    path = f._path(tmp_path)
    path.parent.mkdir()
    path.write_bytes(b"unreadable")
    with pytest.raises(ValueError):
        f.read(tmp_path)
    with pytest.raises(ValueError):
        f.save(tmp_path, item)
    assert path.read_bytes() == b"unreadable"


def editor(app):
    from litreader.gui.favorite_editor import Editor
    app.processEvents()
    dlg = app.activeModalWidget()
    assert isinstance(dlg, Editor)
    return dlg


def test_both_entry_points_and_edit_archive_restore(ui):
    app, w, pdf, opened, _ = ui
    s = w.search
    s.search.setText("改善")
    settle(app, s)
    press(s, "收藏")
    dlg = editor(app)
    assert EN in dlg.preview.toPlainText() and ZH in dlg.preview.toPlainText()
    dlg.chapter.setCurrentText("主要结果")
    dlg.project.setCurrentText("课题甲")
    dlg.note.setPlainText("注意随访长度")
    dlg.submit.click()
    app.processEvents()
    press(s, "查看证据卡片")
    app.processEvents()
    press(w.result.drawer.ev_card, "已收藏")
    dlg = editor(app)
    assert dlg.note.toPlainText() == "注意随访长度"
    dlg.note.setPlainText("不保存此修改")
    dlg.reject()
    w.nav["favorites"].click()
    app.processEvents()
    page = w.favorites
    assert len(page.filtered) == 1 and page.filtered[0].note == "注意随访长度"
    press(page, "编辑批注")
    dlg = editor(app)
    dlg.note.setPlainText("已核查\n注意随访长度")
    dlg.submit.click()
    app.processEvents()
    page.search.setText("不匹配")
    assert not page.export_btn.isEnabled()
    page.search.setText("已核查")
    app.processEvents()
    press(page, "归档")
    assert not page.filtered
    page.scope.buttons["archived"].click()
    app.processEvents()
    assert not page.export_btn.isEnabled() and page.filtered[0].chapter == "主要结果"
    press(page, "恢复收藏")
    page.scope.buttons["active"].click()
    assert page.filtered[0].note == "已核查\n注意随访长度"
    assert len(f.read(w.cfg.data_dir)) == 1 and not opened


def test_filters_paging_and_export_all_pages(ui, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    app, w, pdf, opened, _ = ui
    for hit in w.search.hits:
        item = f.snapshot(hit.version.run, hit.entry)
        f.save(w.cfg.data_dir, replace(item, chapter="方法" if hit.entry.field == "sample_size" else "结果"))
    w.nav["favorites"].click()
    app.processEvents()
    page = w.favorites
    assert len(page.filtered) == 14
    page.project.setCurrentIndex(page.project.findData("同名课题 · a"))
    assert len(page.filtered) == 13
    page.chapter.setCurrentIndex(page.chapter.findData("方法"))
    assert len(page.filtered) == 11
    page.next.click()
    assert page.number == 1 and page.prev.isEnabled()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(tmp_path / "摘录"), ""))
    page.export_btn.click()
    md = (tmp_path / "摘录.md").read_text("utf-8")
    assert md.count("**原文**") == 11 and EN not in md
    page.export_btn.click()
    assert "同名" in page.status.text()
    assert not opened


def test_jump_checks_current_attachment_and_stale_page(ui):
    from test_gui import spin
    app, w, pdf, opened, _ = ui
    hit = w.search.hits[0]
    f.save(w.cfg.data_dir, f.snapshot(hit.version.run, hit.entry))
    w.nav["favorites"].click()
    page = w.favorites
    page.opener = opened.append
    app.processEvents()
    press(page, "Zotero")
    spin(app, lambda: len(opened) == 1)
    assert opened[0].toString().endswith(f"?page={hit.entry.page}")
    press(page, "Zotero")
    w.nav["home"].click()
    w.nav["favorites"].click()
    app.processEvents()
    pdf.write_bytes(b"new version")
    press(page, "Zotero")
    spin(app, lambda: "已更换" in page.status.text())
    assert len(opened) == 1


def test_reopen_in_another_process_without_original_archive(tmp_path):
    from subprocess import run
    root = tmp_path / "独立配置 #2"
    item = sample(tmp_path)
    f.save(root, replace(item, note="跨进程保留"))
    script = """
import sys
from pathlib import Path
from litreader.gui import favorites
root = Path(sys.argv[1])
item, = favorites.read(root)
assert item.note == '跨进程保留'
assert item.entry.page == 3 and item.entry.excerpt == sys.argv[2]
favorites.export(root/'导出', [item])
"""
    run([sys.executable, "-B", "-c", script, str(root), EN], check=True, cwd=Path(f.__file__).resolve().parents[2])
    assert "跨进程保留" in (root / "导出.md").read_text("utf-8")


def test_missing_hash_and_legacy_receipt(ui):
    from test_gui import spin
    app, w, pdf, opened, _ = ui
    hit = w.search.hits[0]
    run = dict(hit.version.run, identity=dict(attachment_key=hit.entry.key, doi="10.1234/demo"))
    legacy = f.snapshot(dict(run, pdf_sha_after="abc"), hit.entry)
    assert legacy.pdf == "abc" and "10.1234/demo" in legacy.source
    item = f.snapshot(run, hit.entry)
    f.save(w.cfg.data_dir, item)
    w.nav["favorites"].click()
    page = w.favorites
    page.opener = opened.append
    app.processEvents()
    press(page, "Zotero")
    spin(app, lambda: "缺少" in page.status.text())
    assert not opened and "PDF 版本未知" in item.source
