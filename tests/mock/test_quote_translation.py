"""Offline tests for bilingual evidence cards, including opt-in requests for old archives."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import test_realrun as runs
from litreader.analysis import quote_translation as qt
from litreader.gui import evidence

EN = "At 12 weeks, the MCI group improved by 8% (p < 0.05)."
ZH = "第 12 周时，MCI 组改善了 8%（p < 0.05）。"


@pytest.mark.parametrize("bad", [None, {}, EN, ZH.replace("12", "128"), ZH.replace("8%", "8"),
                                 ZH.replace("<", ">"), ZH.replace("MCI", ""), ZH + " 3", "<b>" + ZH])
def test_bad_translation_not_cached(tmp_path, bad):
    assert not qt.store(tmp_path, EN, bad)
    assert not qt.lookup(tmp_path, EN)


def test_cache_is_bound_to_exact_quote(tmp_path):
    assert not qt.eligible("作者纳入了 22 名 MCI 患者") and not qt.eligible("12–24")
    assert qt.store(tmp_path, EN, ZH)
    assert qt.lookup(tmp_path, EN) == ZH
    assert not qt.lookup(tmp_path, EN + " More text.")
    assert not qt.checked("Change: −12", "变化为 12")
    assert qt.checked("Change: −12", "变化为 -12")
    assert not qt.lookup(next(tmp_path.rglob("*.txt")), EN)


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake")
    monkeypatch.setenv("MINERU_API_TOKEN", "fake")
    return runs.setup_run(tmp_path)[2]


def test_writer_to_local_cache_only(config, tmp_path):
    base = runs.topic_llm("existing", "认知与步态")
    writers = []
    def tx(url, headers, body, timeout):
        prompt = json.loads(body)["messages"][0]["content"]
        assert prompt != qt.SYSTEM
        if "context_zh" not in prompt:
            return base(url, headers, body, timeout)
        writers.append(prompt)
        def fact(quote, zh, field):
            return dict(field=field, value="Gait", context=quote, context_zh=zh, block_id="b0",
                        physical_page=1, label="PAPER")
        out = {"facts": [fact("Gait study title", "步态研究题名", "study_title"),
                         fact("Gait fabricated", "虚构的步态", "foo")]}
        return 200, json.dumps({"choices": [{"message": {"content": json.dumps(out)}}]}).encode()

    receipt, ui, *_ = runs.go(config, tmp_path, ["y", ""], tx=tx)
    facts, _, _ = evidence.load(receipt)
    assert len(writers) == len(facts) == 1 and "引文" in ui.text
    assert qt.lookup(config.data_dir, facts[0].excerpt) == "步态研究题名"
    assert not qt.lookup(config.data_dir, "Gait fabricated")
    assert "步态研究题名" not in Path(receipt["evidence"]).read_text("utf-8")
    assert "步态研究题名" not in json.dumps(receipt, ensure_ascii=False)


def test_old_card_consent_cached_reopen_and_copy(config, tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QLabel
    from PySide6.QtCore import QThreadPool
    from litreader.gui.evidence_panel import EvidencePanel
    from litreader.llm.client import LAST_USAGE
    app = QApplication.instance() or QApplication([])
    sent, copies, before = [], [], dict(LAST_USAGE)

    def fake(url, headers, body, timeout):
        sent.append(json.loads(json.loads(body)["messages"][1]["content"]))
        return 200, json.dumps({"choices": [{"message": {"content": json.dumps({"zh": ZH})}}],
                                "usage": {"prompt_tokens": 7654}}).encode()

    monkeypatch.setattr(qt, "urllib_transport", fake)
    monkeypatch.setattr(QApplication, "clipboard", lambda: type("Fake", (), {"setText": copies.append})())
    answers = iter([QMessageBox.No, QMessageBox.Yes, QMessageBox.Yes, QMessageBox.Yes])
    monkeypatch.setattr(QMessageBox, "question", lambda *args: next(answers))
    archive = tmp_path / "old.md"
    original = (evidence.FACTS + "\n| primary_outcome | 8% | " + EN +
                " | b3 | [p1](zotero://open-pdf/library/items/PDF00001?page=1) |")
    archive.write_text(original, "utf-8")
    receipt = {"paper": {"attachment_key": "PDF00001"}, "evidence": str(archive)}
    panel = EvidencePanel(None)
    panel.resize(600, 520)
    panel.show()

    def visible(kind):
        app.processEvents()
        return {w.text(): w for w in panel.scroll.findChildren(kind) if w.isVisible()}

    try:
        panel.load(receipt, config)
        action = visible(QPushButton)["翻译成中文"]
        action.click()
        assert not sent and not panel._running
        def offline(*args):
            raise TimeoutError("private data")
        monkeypatch.setattr(qt, "urllib_transport", offline)
        action.click()
        assert QThreadPool.globalInstance().waitForDone(3000)
        app.processEvents()
        assert "翻译失败" in panel.notice.text() and "private" not in panel.notice.text()
        assert action.isEnabled() and EN in visible(QLabel) and not qt.lookup(config.data_dir, EN)
        monkeypatch.setattr(qt, "urllib_transport", fake)
        action.click()
        assert not action.isEnabled()
        assert QThreadPool.globalInstance().waitForDone(3000)
        assert ZH in visible(QLabel) and EN in visible(QLabel)
        assert sent == [{"quote": EN}] and dict(LAST_USAGE) == before
        panel.load(receipt, config)
        assert "翻译成中文" not in visible(QPushButton) and ZH in visible(QLabel)
        visible(QPushButton)["复制原文"].click()
        assert copies == [EN] and len(sent) == 1 and archive.read_text("utf-8") == original
        other = tmp_path / "second.md"
        other.write_text(original.replace(EN, "Also: " + EN), "utf-8")
        panel.load({**receipt, "evidence": str(other)}, config)
        visible(QPushButton)["翻译成中文"].click()
        panel.load({}, config)
        assert QThreadPool.globalInstance().waitForDone(3000)
        app.processEvents()
        assert not panel._running and qt.lookup(config.data_dir, "Also: " + EN) == ZH
        assert "已保存" not in panel.notice.text() and ZH not in visible(QLabel)
    finally:
        panel.close()
