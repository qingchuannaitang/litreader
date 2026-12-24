"""Use synthetic PDFs and local simulated services. Never launch an app or change the clipboard."""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import test_realrun as runs
from litreader.gui import evidence

KEY = "PDF00001"


def sample(count=1):
    return "\n".join([evidence.FACTS, "| 字段 | 原始值 | 原文片段 | block | 页 |",
        "|---|---|---|---|---|",
        *(f"| sample_size_total | {i} | group \\| n = {i} | b{i} | [p{i}](zotero://open-pdf/library/items/{KEY}?page={i}) |"
          for i in range(1, count+1)),
        "## 重复字段（已去重，仅存档）",
        "| ignored | 11 | group | b3 | [p3](zotero://open-pdf/library/items/PDF00001?page=3) |",
        evidence.UNKNOWN,
        "1. **随访时间** — 原文未给出　\x60impact=1 reproducibility\x60",
        "2. **题名** — 未给出　\x60impact=0 metadata\x60 **已解决（ZOTERO）**",
        "3. **均值** — 未给出　\x60impact=-1 malformed\x60 **MALFORMED：bad**",
        "## 运行信息"])


def test_fact_rows_and_unresolved_only():
    facts, pending = evidence.parse(sample(3), KEY)
    assert [f.page for f in facts] == [1, 2, 3]
    assert facts[1].excerpt == "group | n = 2" and facts[1].matches("样本量 GROUP 2")
    assert not facts[1].matches("missing")
    assert [p.field for p in pending] == ["随访时间"] and not pending[0].page
    assert evidence.parse("\x60\x60\x60json\n" + sample() + "\n\x60\x60\x60", KEY) == ([], [])


@pytest.mark.parametrize("change", [("page=1", "page=7"), (KEY, "BADKEY00"), ("zotero://", "https://")])
def test_mismatches_are_not_clickable(change):
    facts, pending = evidence.parse(sample().replace(*change), KEY)
    assert not facts and len(pending) == 2
    assert not pending[0].key and pending[0].page is None


def test_missing_and_unreadable(tmp_path):
    path = tmp_path / "old.md"
    r = {"evidence": str(path)}
    assert "找不到" in evidence.load(r)[2]
    path.write_bytes(b"\xff")
    assert "无法读取" in evidence.load(r)[2]
    assert evidence.load({})[2]


@pytest.fixture
def paper(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake")
    monkeypatch.setenv("MINERU_API_TOKEN", "fake")
    vault, pdf, cfg = runs.setup_run(tmp_path)
    r, *_ = runs.go(cfg, tmp_path, ["y", ""])
    return r, replace(cfg, zotero_data_dir=tmp_path / "Zotero"), pdf


def test_real_renderer_roundtrip_and_pdf_replaced(paper):
    r, cfg, pdf = paper
    before = Path(r["evidence"]).read_bytes()
    facts, _, message = evidence.load(r)
    assert len(facts) == 1 and not message
    item = facts[0]
    assert item.title == "总样本量" and item.value == "89" and "89 名老年人" in item.excerpt
    assert evidence.checked_url(item, r, cfg.zotero_data_dir) == (
        f"zotero://open-pdf/library/items/{KEY}?page=1", "")
    assert not evidence.checked_url(item, {}, None)[0]
    pdf.write_bytes(b"%PDF another version")
    url, error = evidence.checked_url(item, r, cfg.zotero_data_dir)
    assert not url and "更换" in error
    assert Path(r["evidence"]).read_bytes() == before


def test_search_paging_and_actions(paper, tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QPushButton
    from litreader.gui.result import ResultPage
    from PySide6.QtCore import QThreadPool
    app = QApplication.instance() or QApplication([])
    r, cfg, pdf = paper
    calls, copies = [], []
    monkeypatch.setattr(QApplication, "clipboard", lambda: type("Fake", (), {"setText": copies.append})())
    pg = ResultPage(opener=calls.append)
    pg.resize(1150, 780)
    pg.load(r, cfg)
    pg.show()
    try:
        pg.top_bar.seg.buttons["evidence"].click()
        app.processEvents()
        panel = pg.drawer.ev_card
        assert panel.tabs.current() == "facts" and panel.total.text() == "1 条"
        buttons = panel.scroll.findChildren(QPushButton)
        next(b for b in buttons if "复制原文" in b.text()).click()
        assert copies == [panel.entries["facts"][0].excerpt]
        jump = next(b for b in buttons if "Zotero" in b.text())
        jump.click()
        assert QThreadPool.globalInstance().waitForDone(3000)
        app.processEvents()
        assert calls[0].toString().endswith("PDF00001?page=1")
        pdf.write_bytes(b"other")
        jump.click()
        assert QThreadPool.globalInstance().waitForDone(3000)
        app.processEvents()
        assert len(calls) == 1 and "更换" in panel.notice.text()
        other = tmp_path / "second.md"
        other.write_text(sample(12), "utf-8")
        pg.open_drawer({**r, "evidence": str(other)}, "evidence")
        panel.forward.click()
        assert panel.index == 1 and panel.page_label.text() == "2 / 2"
        panel.search.setText("b12")
        assert panel.total.text() == "1 条" and panel.index == 0
        panel.search.clear()
        panel.tabs.buttons["pending"].click()
        assert panel.total.text() == "1 条"
        panel.tabs.buttons["stats"].click()
        assert panel.stack.currentIndex() == 1
        pg.open_drawer({**r, "receipt": None, "evidence": None}, "evidence")
        assert panel.tabs.current() == "stats" and not panel.entries["facts"]
        pg.close_drawer()
        assert all(sc.isEnabled() for sc in pg._list_shortcuts)
    finally:
        pg.close()
