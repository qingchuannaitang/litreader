"""Offline recovery across independent runs. All papers, keys, uploads and responses are synthetic."""
import json
import re
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import test_realrun as R
import test_v105 as V
from litreader import checkpoints, realrun
from litreader.errors import Stop
from litreader.gui import history, runner
from litreader.llm.client import AllProvidersFailed


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "mock-key-should-not-be-stored")
    monkeypatch.setenv("MINERU_API_TOKEN", "mock-token-do-not-copy")
    return R.setup_run(tmp_path, vision=False)[2]


def reply(data):
    return 200, json.dumps({"choices": [{"message": {"content": json.dumps(data)}}],
                            "usage": {"prompt_tokens": 13, "completion_tokens": 5}}).encode()


class Model:
    def __init__(self, failure=None):
        self.calls, self.failure = [], failure

    def __call__(self, url, headers, body, timeout):
        system, user = [m["content"] for m in json.loads(body)["messages"]]
        if "图表清单" in user:
            match = re.search(r"长文第 (\d+)/", system)
            kind = "writer-" + (match[1] if match else "1")
        else:
            kind = "topic" if "主题文件夹" in system else "study"
        self.calls.append(kind)
        if kind == self.failure:
            return 503, b""
        if kind.startswith("writer-") and kind != "writer-1":
            bid = re.search(r"\[(b\d+)\|p3\|text\]", user)[1]
            return reply({"sections": {"s4": {"paragraphs": [
                {"text": "分段结果" + bid, "label": "INFERENCE", "basis_block_ids": [bid]}]}}})
        return R.topic_llm("existing", "认知与步态")(url, headers, body, timeout)


def test_resume_second_chunk_after_network_failure(tmp_path, cfg):
    tx = Model("writer-2")
    with pytest.raises(AllProvidersFailed):
        V.read(tmp_path, cfg, V.Parsed(extra=V.LONG), ["y", "y", ""], tx)
    runs, _ = history.read(cfg.data_dir)
    assert len(runs) == 1 and runs[0]["can_resume"] and not cfg.dry_run_root.exists()
    cp = runs[0]["checkpoint"]
    assert cp["saved"] == {"study": 1, "writer": 1}
    files = list(cfg.data_dir.glob("jobs/*/checkpoints/*/*.json"))
    assert len(files) == 2
    for file in files:
        s = file.read_text("utf-8")
        assert "mock-key" not in s and "mock-token" not in s and "messages" not in s
    retry, fake = Model(), V.Parsed()
    result = V.read(tmp_path, cfg, fake, ["y", "y", ""], retry)
    assert not fake.calls and retry.calls[0] == "writer-2" and "writer-1" not in retry.calls
    assert result["checkpoint"]["reused"] == {"writer": 1, "study": 1}
    assert result["actual"]["writer"]["in"] == 13 * (cp["chunks"] - 1)
    assert "分段结果" in Path(result["note"]).read_text("utf-8")
    assert result["calibration"]["recorded"] == {}
    assert not any(r["can_resume"] for r in history.read(cfg.data_dir)[0])


def interrupted(tmp_path, cfg):
    with pytest.raises(realrun.Cancelled):
        R.go(cfg, tmp_path, ["y", "", "q"], tx=R.topic_llm("new", "示例主题"))
    run = history.read(cfg.data_dir)[0][0]
    assert run["can_resume"] and run["checkpoint"]["saved"]["topic"] == 1
    return run


def resume(cfg, tmp_path, r, answers, tx, env=None):
    zt, _ = R.zot_fake(tmp_path / "Zotero/storage")
    ui = R.ScriptUI(answers)
    result = runner.run_text(r["command"], ui, cfg=cfg, resume_from=r, llm_tx=tx, env=env,
                             zotero=R.ZoteroClient(zt), pages_fn=lambda p: 2, stats_fn=R.STATS)
    return result["receipt"], ui


def test_history_resume_no_upload_no_mineru_key_no_model_call(tmp_path, cfg):
    run = interrupted(tmp_path, cfg)
    class NoMinerU(dict):
        def get(self, k, default=None):
            assert k != cfg.mineru_token_name
            return super().get(k, default)

    def forbidden(*args):
        pytest.fail("unexpected model call")

    result, ui = resume(cfg, tmp_path, run, ["y", "", "1"], forbidden, NoMinerU(DEEPSEEK_API_KEY="fake"))
    assert "已有解析缓存，不上传" in ui.text and "发现未完成" in ui.text
    assert result["actual"] == {} and result["tokens"] == {"prompt": 0, "completion": 0}
    assert result["checkpoint"]["reused"] == {"writer": 1, "topic": 1, "study": 1}
    with pytest.raises(Stop, match="已完成"):
        resume(cfg, tmp_path, run, [], forbidden)


def test_can_choose_fresh_run_and_ordinary_repeat(tmp_path, cfg):
    interrupted(tmp_path, cfg)
    for answer in ("f", "y"):
        tx = Model()
        result, _, fake, _ = R.go(cfg, tmp_path, [answer, ""], tx=tx)
        assert tx.calls == ["study", "writer-1", "topic"] and not fake.calls
        assert not result["checkpoint"]["resumed"]


def test_different_pdf_rejected_before_resuming(tmp_path, cfg):
    run = interrupted(tmp_path, cfg)
    pdf = tmp_path / "another.pdf"
    pdf.write_bytes(b"%PDF-1.4 revised")
    zt, _ = R.zot_fake(tmp_path / "Zotero/storage")
    def zot(url):
        return (200, pdf.as_uri().encode()) if url.endswith("/file/view/url") else zt(url)
    with pytest.raises(Stop, match="PDF 版本"):
        realrun.run(cfg, run["command"], R.ScriptUI([]), resume_from=run, zotero=R.ZoteroClient(zot),
                    llm_tx=lambda *a: pytest.fail("no model on mismatch"))


def test_corrupt_checkpoint_requires_new_consent(tmp_path, cfg):
    run = interrupted(tmp_path, cfg)
    path = next(cfg.data_dir.glob("jobs/*/checkpoints/*/writer-*.json"))
    damaged = json.loads(path.read_text("utf-8"))
    damaged["data"]["text"] = "{}"
    path.write_text(json.dumps(damaged), "utf-8")
    tx = Model()
    with pytest.raises(realrun.Cancelled, match="取消重新调用"):
        resume(cfg, tmp_path, run, ["y", "", "n"], tx)
    assert not tx.calls and not cfg.dry_run_root.exists()
    result, _ = resume(cfg, tmp_path, run, ["y", "", "y", "1"], tx)
    assert tx.calls == ["writer-1"] and result["actual"]["writer"]["in"] == 7


def test_checkpoint_scope_and_validation(tmp_path, cfg):
    ui = R.ScriptUI([])
    asks = []
    chain = cfg.llm.chain("extract")
    tx = lambda *_: reply({"items": []})
    def call(session, kind, providers=chain, valid=True):
        step = session.step(kind)
        step(providers, [{"role": "user", "content": "unchanged"}], tx, {"DEEPSEEK_API_KEY": "test"})
        info = {}
        step.finish(info, valid)
        return info.get("cached")
    s1 = checkpoints.Session(tmp_path, {"pdf": 1}, None, ui, lambda *args: asks.append(args))
    s1.template, s1.project = "v1", "old"
    for stage in ("cross", "wording", "lens"):
        assert not call(s1, stage)
    assert not call(s1, "topic", valid=False)
    s2 = checkpoints.Session(tmp_path, {"pdf": 1}, s1.folder, ui, lambda *args: asks.append(args))
    s2.template, s2.project = "v1", "new"
    assert call(s2, "cross") and call(s2, "wording")
    assert not call(s2, "lens") and not call(s2, "topic")
    s2.template = "v2"
    assert not call(s2, "cross")
    s2.template = "v1"
    assert not call(s2, "wording", [replace(chain[0], model="changed")])
    assert len(asks) == 3


def test_parser_version_and_unusable_cache_require_token(tmp_path, cfg):
    R.go(cfg, tmp_path, ["y", ""])
    other = replace(cfg, mineru_model="other-parser")
    with pytest.raises(Stop, match="MinerU Token"):
        realrun.run(other, "精读 Gait study title", R.ScriptUI([]), env={"DEEPSEEK_API_KEY": "fake"},
                     zotero=R.ZoteroClient(R.zot_fake(tmp_path / "Zotero/storage")[0]))
    old = next(cfg.data_dir.glob("jobs/*/mineru/extracted/*_content_list.json"))
    before = old.read_bytes()
    _, _, fake, _ = R.go(other, tmp_path, ["y", ""])
    assert fake.calls and old.read_bytes() == before
    assert not R.go(other, tmp_path, ["y", ""])[2].calls


def test_resume_after_vision_and_crosscheck(tmp_path, monkeypatch):
    for key in ("MINERU_API_TOKEN", "DEEPSEEK_API_KEY", "MINIMAX_API_KEY"):
        monkeypatch.setenv(key, "fake")
    cfg = R.setup_run(tmp_path, vision=True)[2]
    base = R.topic_llm("new", "示例主题")

    def tx(url, headers, body, timeout):
        msgs = json.loads(body)["messages"]
        if isinstance(msgs[0]["content"], list):
            return reply({"title": "示例流程", "finding": "流程图中展示了参与者的分组"})
        if "读图描述" in msgs[-1]["content"]:
            return reply({"claims": [{"claim": "展示参与者的分组", "verdict": "UNVERIFIABLE"}]})
        return base(url, headers, body, timeout)

    with pytest.raises(realrun.Cancelled):
        V.read(tmp_path, cfg, V.Parsed(), ["y", "", "q"], tx)
    def forbidden(*args):
        pytest.fail("reviewed figures should not be sent again")
    r = V.read(tmp_path, cfg, V.Parsed(), ["y", "", "1"], forbidden)
    hits = r["checkpoint"]["reused"]
    assert hits["vision"] == hits["cross"] > 0
    assert not r["actual"]


def test_interrupted_process_without_receipt(tmp_path, cfg):
    # Simulate process loss after a validated call, before a stop receipt can be recorded.
    class PowerLoss(BaseException):
        pass

    tx = Model()
    def crash(*args):
        reply = tx(*args)
        if tx.calls[-1] == "writer-2":
            raise PowerLoss()
        return reply
    with pytest.raises(PowerLoss):
        V.read(tmp_path, cfg, V.Parsed(extra=V.LONG), ["y", "y", ""], crash)
    assert not history.read(cfg.data_dir)[0]
    retry = Model()
    r = V.read(tmp_path, cfg, V.Parsed(), ["y", "y", ""], retry)
    assert retry.calls[0] == "writer-2" and r["checkpoint"]["reused"]["writer"] == 1


def test_damaged_extraction_requires_consent_before_upload(tmp_path, cfg):
    r = interrupted(tmp_path, cfg)
    old = next(cfg.data_dir.glob("jobs/*/mineru/extracted/*_content_list.json"))
    old.write_text("[", "utf-8")
    with pytest.raises(Stop, match="MinerU Token"):
        resume(cfg, tmp_path, r, [], Model(), {"DEEPSEEK_API_KEY": "fake"})
    fake = V.Parsed()
    with pytest.raises(realrun.Cancelled):
        V.read(tmp_path, cfg, fake, ["n"], Model())
    assert not fake.calls and old.read_text("utf-8") == "[" and not cfg.dry_run_root.exists()


def test_history_window_to_resumed_note(tmp_path, cfg):
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QPushButton
    from litreader.gui.app import MainWindow
    from test_gui import spin

    app = QApplication.instance() or QApplication([])
    with pytest.raises(AllProvidersFailed):
        V.read(tmp_path, cfg, V.Parsed(extra=V.LONG), ["y", "y", ""], Model("writer-2"))
    retry, fake = Model(), V.Parsed()
    kw = dict(zotero=R.ZoteroClient(R.zot_fake(tmp_path / "Zotero/storage")[0]),
              llm_tx=retry, pages_fn=lambda _: 3, stats_fn=R.STATS,
              mineru_kwargs={"req": fake.req, "put": fake.put, "sleep": lambda s: None})
    w = MainWindow(cfg=cfg, run_kwargs=kw, check_updates=False)
    try:
        w.show()
        w.nav["history"].click()
        def buttons():
            return [b for b in w.history.findChildren(QPushButton) if b.text() == "断点续读" and b.isVisible()]
        spin(app, buttons)
        buttons()[0].click()
        flow = w.flow
        for kind, key in (("cost", "y"), ("long_paper", "y"), ("template", "")):
            spin(app, lambda: flow.req and flow.req["kind"] == kind)
            if kind == "cost":
                assert "主笔剩余" in flow.req["data"]["resume"] and not flow.req["data"]["upload"]
                assert not retry.calls
            flow._answer(key)
        spin(app, lambda: not w.running and w.last_result)
        assert w.last_result["checkpoint"]["reused"]["writer"] == 1
        assert retry.calls[0] == "writer-2" and not fake.calls
        assert Path(w.last_result["note"]).is_file()
    finally:
        if w.running:
            w.cancel_run()
            spin(app, lambda: not w.running)
        w.close()
