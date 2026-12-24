"""Offline comparison tests. Synthetic Zotero keys, local archives and translation cache only."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from litreader.analysis import quote_translation as quotes
from litreader.gui import comparison as model, evidence


def paper(root, i, fields=None):
    key = f"PDF0000{i}"
    path = root / f"source-{i}.md"
    lines = [evidence.FACTS, "| 字段 | 原始值 | 原文片段 | block | 页 |", "|---|---|---|---|---|"]
    if fields is None:
        fields = [("sample_size_total" if i == 1 else "n_total", str(100 + i)),
                  ("follow_up_duration", f"{i} weeks")]
        if i != 2:
            fields.append(("control", "standard care"))
    for j, (field, value) in enumerate(fields, 1):
        lines.append(f"| {field} | {value} | Reported {value} | b{j} | "
                     f"[p{j}](zotero://open-pdf/library/items/{key}?page={j}) |")
    lines += [evidence.UNKNOWN, "1. **排除项** — 尚未解决"]
    path.write_text("\n".join(lines), "utf-8")
    return {"paper": {"title_zh": f"论文{i}", "title_en": f"Study {i}", "author_last": f"Lin{i}",
                      "year": "2025", "item_key": f"AAAA111{i}", "attachment_key": key},
            "topic": {"folder": "步态"}, "status": "DRY_RUN_COMPLETE", "evidence": str(path)}


def test_completed_version_survives_later_cancellation(tmp_path):
    a, b = paper(tmp_path, 1), paper(tmp_path, 2)
    stopped = dict(a, status="CANCELLED")
    recent = dict(a, evidence="new.md")
    rows = model.candidates([stopped, recent, b, a, dict(b, evidence=None)])
    assert [r["evidence"] for r in rows] == ["new.md", b["evidence"]]
    assert model.candidates([recent, a], a)[0]["evidence"] == a["evidence"]
    assert model.candidates([a], stopped)[0]["evidence"] == a["evidence"]


@pytest.mark.parametrize("ids", [(1,), (1, 1), (1, 2, 3, 4, 5, 6)])
def test_reject_invalid_selection(tmp_path, ids):
    with pytest.raises(ValueError, match="2–5"):
        model.compare([paper(tmp_path, i) for i in ids])


def test_aliases_multiple_sources_and_missing_fields(tmp_path):
    rows = model.candidates([paper(tmp_path, 1, [("sample_size_total", "120"), ("n", "40"),
        ("primary_outcome", "speed"), ("primary_endpoint", "balance"),
        ("score_6_weeks", "2.4 m/s"), ("score_12_weeks", "3.2 m/s"), ("other", "UNKNOWN")]),
        paper(tmp_path, 2, [("n_total", "72"), ("primary_outcomes", "memory"), ("score_6_weeks", "8 km/h")])])
    papers = model.compare(rows)
    assert model.fields(papers, True) == ["总样本量", "主要结局", "score_6_weeks"]
    assert len(model.fields(papers)) == 5
    assert [e.value for e in papers[0].cells["主要结局"]] == ["speed", "balance"]
    text = model.markdown(papers, model.fields(papers), tmp_path)
    assert "2.4 m/s" in text and "8 km/h" in text and "3.2 m/s" in text and " | — |" in text
    assert "排除项" not in text and "UNKNOWN" not in text


@pytest.mark.parametrize("failure", ["missing", "mismatch", "no facts"])
def test_unusable_archive_is_not_a_blank_column(tmp_path, failure):
    a, b = paper(tmp_path, 1), paper(tmp_path, 2, [] if failure == "no facts" else None)
    if failure == "missing":
        b["evidence"] = str(tmp_path / "gone.md")
    elif failure == "mismatch":
        b["paper"]["attachment_key"] = "OTHER123"
    with pytest.raises(ValueError, match="论文2"):
        model.compare(model.candidates([a, b]))


def test_export_footnotes_escaping_and_no_overwrite(tmp_path):
    a = paper(tmp_path, 1, [("sample_size_total", "101"), ("other", r"x \| y [[link]] <b>")])
    b = paper(tmp_path, 2)
    a["paper"]["title_zh"] = "A|B\n![image](https://example.org)"
    papers = model.compare(model.candidates([a, b]))
    assert quotes.store(tmp_path, "Reported 101", "报告了 101 人")
    names = model.fields(papers)
    target = model.save(tmp_path / "export", papers, names, tmp_path)
    text = target.read_text("utf-8")
    assert target.name == "export.md" and "AI 参考译文　报告了 101 人" in text
    assert "[^1]: 论文 1" in text and "PDF00001 · 第 1 页 · b1" in text and str(tmp_path) not in text
    assert r"A\|B" in text and r"x \| y" in text and "[[link]]" not in text and "<b>" not in text
    with pytest.raises(FileExistsError):
        model.save(target, papers, names[:1], tmp_path)
    assert target.read_text("utf-8") == text


def test_result_to_source_and_filtered_export(tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QPushButton
    from litreader.gui.result import ResultPage
    from litreader.gui.compare_dialog import CompareDialog
    app = QApplication.instance() or QApplication([])
    rows = [paper(tmp_path, i) for i in range(1, 7)]
    rows[4] = paper(tmp_path, 5, [("test_long_identifier_without_spaces", "LongWord" * 16)])
    before = {p: p.read_bytes() for p in tmp_path.glob("*.md")}
    for i, r in enumerate(rows):
        folder = tmp_path / "jobs" / str(i)
        folder.mkdir(parents=True)
        (folder / f"receipt-2026-10-{10-i}.json").write_text(json.dumps(r), "utf-8")
    monkeypatch.setattr(quotes, "translate", lambda *args: pytest.fail("unexpected translation request"))
    assert quotes.store(tmp_path, "Reported 101", "报告了 101 人")
    opened = []
    page = ResultPage(opener=opened.append)
    page.resize(1120, 800)
    page.load(rows[0], SimpleNamespace(data_dir=tmp_path, vault_root=tmp_path, dry_run_root=tmp_path))
    page.show()
    page.compare_btn.click()
    app.processEvents()
    w = page.findChild(CompareDialog)
    try:
        assert w.list.count() == 6 and len(w.selected) == 1 and not w.start.isEnabled()
        w.search.setText("Study Lin2 步态")
        assert w.list.item(0).isHidden() and not w.list.item(1).isHidden()
        w.list.item(1).setSelected(True)
        assert len(w.selected) == 2 and w.start.isEnabled()
        w.search.clear()
        w.list.selectAll()
        assert len(w.selected) == 6 and not w.start.isEnabled()
        w.list.item(5).setSelected(False)
        w.resize(810, 630)
        w.start.click()
        app.processEvents()
        assert len(w.papers) == 5 and w.stack.currentIndex() == 1
        assert not w.scroll.horizontalScrollBar().maximum()
        value = w.grid.itemAtPosition(6, 5).layout().itemAt(0).widget()
        assert value.height() >= value.heightForWidth(value.width())
        w.scope.buttons["shared"].click()
        assert not w.names and not w.export.isEnabled()
        w.reject()
        for i in (2, 3, 4):
            w.list.item(i).setSelected(False)
        w.picker_view.buttons["selected"].click()
        assert w.list.item(3).isHidden()
        w.start.click()
        w.scope.buttons["shared"].click()
        app.processEvents()
        assert w.names == ["总样本量", "随访时间"]
        ref = next(b for b in w.scroll.findChildren(QPushButton) if b.isVisible() and
                   b.accessibleName().startswith("总样本量 · 论文1"))
        ref.click()
        app.processEvents()
        assert w.stack.currentIndex() == 2 and not w.source.tabs.isVisible()
        assert len(w.source.entries["facts"]) == 1
        assert "报告了 101 人" in [x.text() for x in w.source.findChildren(QLabel) if x.isVisible()]
        w.reject()
        assert w.stack.currentIndex() == 1 and w.scope.current() == "shared"
        dest = tmp_path / "compare.md"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (str(dest), ""))
        w.export.click()
        doc = dest.read_text("utf-8")
        assert "总样本量" in doc and "standard care" not in doc and "对照组" not in doc
        w.export.click()
        assert "未覆盖" in w.status.text()
        assert not opened and all(p.read_bytes() == s for p, s in before.items())
    finally:
        w.accept()
        page.close()
