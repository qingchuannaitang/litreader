"""Cross-paper search over synthetic local data. No network, real clipboard or external opener."""
from __future__ import annotations

import hashlib
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import test_history as H
from test_quote_translation import EN, ZH
from litreader.analysis import quote_translation as qt
from litreader.gui import evidence
from litreader.gui import evidence_search as search


def line(name="primary_outcome", value="8%", quote=EN, page=3, key="PDF00001"):
    return f"| {name} | {value} | {quote} | b{page} | [p{page}](zotero://open-pdf/library/items/{key}?page={page}) |"


def put(root, n, *lines, parent="AAAA1111", project="a", year=2024, sha=None, **extra):
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"archive-{n}.md"
    path.write_text("\n".join((evidence.FACTS, *lines)), "utf-8")
    return H.save(root, n, evidence=str(path), paper=dict(title_zh="示例研究 " + parent, year=year,
                  author_last="Lin", item_key=parent, journal="Demo"),
                  identity=dict(attachment_key="PDF00001", parent_key=parent, pdf_sha256=sha or f"{n:064x}"),
                  project=dict(project_id=project, project_title="同名课题", project_version=n), **extra)


def find(idx, query="", scope="all", field="", **filters):
    return search.search(search.select(idx, **filters), search.patterns(query), scope, field)


def test_bilingual_across_papers_scoped_and_read_only(tmp_path, monkeypatch):
    put(tmp_path, 1, line(), line("sample_size", "98", "We included 98 individuals."))
    put(tmp_path, 2, line("primary_endpoint", "8%", EN, 5), parent="AAAA2222", project="b", year=2021)
    assert qt.store(tmp_path, EN, ZH)
    def forbidden(*_):
        pytest.fail("unexpected model, network or write")
    for method in ("store", "translate", "chat", "urllib_transport"):
        monkeypatch.setattr(qt, method, forbidden)
    def digest():
        return {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    before = digest()
    idx = search.scan(tmp_path)
    hits, count = find(idx, "主要结局 Mci 改善 8%")
    assert count == 2 and [h.entry.page for h in hits] == [5, 3]
    assert all(h.translation == ZH for h in hits)
    assert find(idx, "改善", "original") == ([], 0)
    assert find(idx, "improved", "translation") == ([], 0)
    assert find(idx, "12 周", "translation", project="id:a")[1] == 1
    assert find(idx, "8%", "fields", "主要结局", year="2021")[1] == 1
    assert find(idx, "sample_size", "fields")[1] == 1
    assert find(idx, "98 MCI") == ([], 0)  # terms must belong to a single hit
    assert find(idx, "MCI", project="id:b", year="2024") == ([], 0)
    assert before == digest()


def test_latest_chosen_before_keyword_and_versions_never_merged(tmp_path):
    put(tmp_path, 1, line(quote="Only the early version contains this"))
    put(tmp_path, 2, line(quote="Later version"), project="b")
    put(tmp_path, 3, line(quote="not completed"), status="STOPPED")
    idx = search.scan(tmp_path)
    assert find(idx, "early", latest=True) == ([], 0)
    hits, count = find(idx, "version")
    assert count == 1 and [h.version.number for h in hits] == [2, 1]
    assert hits[0].version.run["identity"]["pdf_sha256"] == f"{2:064x}"
    assert "第 1 次精读" in hits[1].version.source
    assert find(idx, "early", latest=True, project="id:a")[1] == 1
    assert find(idx, "completed") == ([], 0)
    H.save(tmp_path, 4, evidence=str(tmp_path / "gone.md"))
    idx = search.scan(tmp_path)
    assert find(idx, "version", latest=True) == ([], 0)
    assert "找不到" in search.select(idx, latest=True)[0].issue


def test_ignore_unverified_unknown_wrong_page_and_damaged_archives(tmp_path):
    put(tmp_path, 1, line(key="BADKEY00"), line(value="UNKNOWN"), evidence.UNKNOWN,
        "1. **随访时间** — 原文未给出　\x60impact=1 reproducibility\x60")
    put(tmp_path, 2, line().replace("page=3", "page=9"))
    put(tmp_path, 3, "~~~")
    (tmp_path / "archive-3.md").write_bytes(b"\xff")
    H.save(tmp_path, 4)
    put(tmp_path, 5, line())
    (tmp_path / "jobs/simulated/receipt-bad.json").write_text("not json", "utf-8")
    idx = search.scan(tmp_path)
    assert idx.skipped == 1 and sum(bool(v.issue) for v in idx.versions) == 4
    hits, count = find(idx)
    assert count == len(hits) == 1 and hits[0].version.number == 5
    assert find(idx, "随访") == ([], 0)


def test_cached_translation_must_match_full_quote(tmp_path):
    put(tmp_path, 1, line(), line(quote=EN+" More detail.", page=4))
    assert qt.store(tmp_path, EN, ZH)
    idx = search.scan(tmp_path)
    assert len(find(idx, scope="translation")[0]) == 1
    assert len(find(idx, "MCI")[0]) == 2
    next(tmp_path.glob("quote_translations/*.txt")).write_text(ZH.replace("8%", "10%"), "utf-8")
    assert find(search.scan(tmp_path), "改善") == ([], 0)


def test_literal_and_numeric_matching(tmp_path):
    put(tmp_path, 1, line("n", "112", "112 people completed 12.5 weeks"),
        line("sample_size", "12", "There were 12 participants [a+b].", 4),
        line("effect_size", "−0.08", "The mean difference was −0.08 (8%).", 5))
    idx = search.scan(tmp_path)
    assert [h.entry.page for h in find(idx, "12")[0]] == [4]
    assert find(idx, "8")[1] == 1
    assert find(idx, "-0.08 8％")[1] == 1
    assert find(idx, "[A+B]")[1] == 1
    assert find(idx, ".*") == ([], 0)
    assert find(idx, "5") == ([], 0)


def test_numeric_percent_and_thousands(tmp_path):
    put(tmp_path, 1, line("n", "1,200", "1,200 people. Mean .12, change 9 %."))
    idx = search.scan(tmp_path)
    for term in ("1", "200", "12"):
        assert not find(idx, term)[0]
    for term in ("1,200", ".12", "9%"):
        assert find(idx, term)[1] == 1


def test_missing_digest_uses_legacy_full_hash(tmp_path):
    pdf = tmp_path / "storage/PDF00001"
    pdf.mkdir(parents=True)
    (pdf / "test.pdf").write_bytes(b"%PDF-1.4")
    digest = hashlib.sha256(b"%PDF-1.4").hexdigest()
    archive = tmp_path / "old.md"
    archive.write_text(evidence.FACTS + "\n" + line(), "utf-8")
    H.save(tmp_path, 1, evidence=str(archive), pdf_sha_after=digest, identity={"attachment_key": "PDF00001"})
    hit = find(search.scan(tmp_path))[0][0]
    assert digest[:8] in hit.version.source
    assert evidence.checked_url(hit.entry, hit.version.run, tmp_path)[0].endswith("?page=3")


def test_scan_beyond_recent_list_and_surface_each_paper_first(tmp_path):
    for i in range(501):
        put(tmp_path, i, line(quote=f"test paper {i}"), line(quote="common", page=4), parent=f"AB{i:06d}")
    idx = search.scan(tmp_path)
    hits, papers = find(idx)
    assert len(hits) == 1002 and papers == 501
    assert len({h.version.paper for h in hits[:501]}) == 501
    assert find(idx, "paper 0")[1] == 1


@pytest.fixture
def ui(tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtCore import QThreadPool, QEvent
    from PySide6.QtWidgets import QApplication
    import gui_fakes
    from litreader.gui.app import MainWindow
    app = QApplication.instance() or QApplication([])
    cfg, kw, _ = gui_fakes.environment(tmp_path)
    cfg = replace(cfg, zotero_data_dir=tmp_path / "Zotero")
    pdf = cfg.zotero_data_dir / "storage/PDF00001/paper.pdf"
    sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
    root = cfg.data_dir
    put(root, 1, line(), line(quote="Older version", page=5), sha=sha)
    put(root, 2, *(line("sample_size", str(i), f"We included {i} people.", i) for i in range(1, 12)), sha=sha)
    put(root, 3, line(quote="Other paper", page=6), parent="AAAA2222", year=2020, project="b", sha=sha)
    H.save(root, 4, evidence=str(tmp_path / "missing.md"), identity={}, paper={"item_key": "MISSING1"})
    assert qt.store(root, EN, ZH)
    opened, copies = [], []
    monkeypatch.setattr(QApplication, "clipboard", lambda: type("Clipboard", (), {"setText": copies.append})())
    w = MainWindow(cfg=cfg, run_kwargs=kw, check_updates=False)
    w.search.opener = opened.append
    w.show()
    assert not w.search.index.versions
    w.nav["search"].click()
    try:
        settle(app, w.search)
        yield app, w, pdf, opened, copies
    finally:
        QThreadPool.globalInstance().waitForDone(5000)
        w.close()
        w.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def settle(app, s):
    from test_gui import spin
    spin(app, lambda: not s.busy, timeout=6)
    for _ in range(4):
        app.processEvents()


def press(s, name):
    from PySide6.QtWidgets import QPushButton
    next(b for b in s.scroll.findChildren(QPushButton) if b.isVisible() and name in b.text()).click()


def test_search_page_paging_reset_filters_and_missing_details(ui):
    from PySide6.QtWidgets import QDialog, QPlainTextEdit
    app, w, pdf, opened, copies = ui
    s = w.search
    assert len(s.hits) == 14 and len(s.issues) == 1 and s.details.isVisible()
    s.details.click()
    dlg = s.findChild(QDialog)
    assert "找不到" in dlg.findChild(QPlainTextEdit).toPlainText()
    dlg.close()
    s.next.click()
    assert s.number == 1 and s.prev.isEnabled()
    s.field.setCurrentIndex(s.field.findData("样本量"))
    s.project.setCurrentIndex(s.project.findData("id:a"))
    s.year.setCurrentIndex(s.year.findData("2024"))
    s.version.setCurrentIndex(1)
    s.search.setText("11")
    settle(app, s)
    assert s.number == 0 and len(s.hits) == 1 and s.hits[0].entry.page == 11
    s.reset_btn.click()
    settle(app, s)
    assert len(s.hits) == 14 and not s.search.text()
    assert s.scroll.horizontalScrollBar().maximum() == 0


def test_search_to_exact_old_card_refresh_and_preserve_query(ui):
    app, w, pdf, opened, copies = ui
    s = w.search
    s.scope.buttons["translation"].click()
    s.search.setText("改善")
    settle(app, s)
    assert len(s.hits) == 1
    press(s, "复制原文")
    assert copies == [EN]
    press(s, "查看证据卡片")
    assert w.result.drawer_open()
    panel = w.result.drawer.ev_card
    assert panel.entries["facts"] == [s.hits[0].entry]
    assert w.result.r["evidence"].endswith("archive-1.md")
    w.nav["search"].click()
    assert s.search.text() == "改善" and s.scope.current() == "translation"
    put(w.cfg.data_dir, 5, line(), parent="OTHER123")
    s.refresh_btn.click()
    settle(app, s)
    assert len(s.hits) == 2 and not opened


def test_verified_jump_stale_result_and_replaced_pdf(ui):
    from test_gui import spin
    app, w, pdf, opened, copies = ui
    s = w.search
    s.search.setText("Older")
    settle(app, s)
    press(s, "Zotero")
    spin(app, lambda: opened)
    assert opened[0].toString().endswith("PDF00001?page=5")
    pdf.write_bytes(b"%PDF-1.4 replacement")
    press(s, "Zotero")
    spin(app, lambda: "更换" in s.status.text())
    assert len(opened) == 1
    w.go("home")
    s._verified(s.jump_id, s.hits[0].entry, "zotero://stale", "")
    assert len(opened) == 1


def test_long_unbroken_evidence_wraps_without_changing_clipboard(ui):
    app, w, pdf, opened, copies = ui
    w.resize(1000, 700)
    quote = "a" * 1000
    put(w.cfg.data_dir, 7, line(value="9" * 500, quote=quote))
    s = w.search
    s.refresh_btn.click()
    s.search.setText("aaaaa")
    settle(app, s)
    assert len(s.hits) == 1
    assert s.scroll.horizontalScrollBar().maximum() == 0
    press(s, "复制原文")
    assert copies == [quote]


def test_no_html_from_evidence_and_no_stale_async_results(ui):
    from litreader.gui.evidence_search_page import marked
    app, w, pdf, opened, copies = ui
    s = w.search
    s.search.setText("some")
    s.search.setText("improved")
    settle(app, s)
    s._results(s.query_id - 1, ([], 0, [], [], "all"))
    s._loaded(s.scan_id - 1, None)
    assert len(s.hits) == 1 and s.hits[0].entry.page == 3
    text = marked('<img src="file:///private">improved & more', s.terms, "fieldv").text()
    assert "<img" not in text and "&lt;img" in text and "&amp;" in text
