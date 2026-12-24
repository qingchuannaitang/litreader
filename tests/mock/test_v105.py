"""1.0.5 regressions: no personal data, network, keychain or live vault."""
import io
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import test_realrun as R
import test_g12_no_vision_run as G
import test_title_translate as T
from litreader import realrun
from litreader.errors import Stop
from litreader.parse.blocks import Block


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake")
    monkeypatch.setenv("MINERU_API_TOKEN", "fake")


class Parsed(R.FakeMinerU):
    def __init__(self, *, image=G.JPG, extra=None):
        super().__init__()
        self.image, self.extra = image, extra

    def req(self, method, url, *args, **kwargs):
        st, data = super().req(method, url, *args, **kwargs)
        if not url.endswith("r.zip"):
            return st, data
        buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(G.mineru_zip_with_figures())) as orig, zipfile.ZipFile(buf, "w") as z:
            for name in orig.namelist():
                b = orig.read(name)
                if name == "images/f1.jpg":
                    b = self.image
                if name.endswith("_content_list.json") and self.extra:
                    b = json.dumps(json.loads(b) + self.extra).encode()
                z.writestr(name, b)
        return st, buf.getvalue()


def read(tmp_path, cfg, fake, answers, tx=None, pdf=None):
    zt, _ = R.zot_fake(tmp_path / "Zotero/storage")

    def zot(url):
        if pdf and url.endswith("/file/view/url"):
            return 200, pdf.as_uri().encode()
        return zt(url)

    return realrun.run(cfg, "精读zotero中的Gait study title，并将精读笔记存入obsidian中",
                       G.EventUI(answers), zotero=R.ZoteroClient(zot),
                       llm_tx=tx or R.topic_llm("existing", "认知与步态"),
                       mineru_kwargs={"req": fake.req, "put": fake.put, "sleep": lambda s: None},
                       pages_fn=lambda p: 3, stats_fn=R.STATS)


def test_revised_pdf_does_not_reuse_stale_crop(tmp_path):
    vault, _, cfg = R.setup_run(tmp_path)

    def linked(r):
        path = Path(r["receipt"]).parent / "figures.json"
        rel = json.loads(path.read_text("utf-8"))["vault_paths"]["Fig1"][0]
        assert rel in Path(r["note"]).read_text("utf-8")
        return vault / rel

    old = read(tmp_path, cfg, Parsed(), ["y", ""])
    first = linked(old)
    with Path(old["note"]).open("a", encoding="utf-8") as out:
        out.write("我的批注")
    original = Path(old["note"]).read_bytes()
    pdf = tmp_path / "revised.pdf"
    pdf.write_bytes(b"%PDF revised")
    newer = G.JPG.replace(b"0", b"1")
    second = linked(read(tmp_path, cfg, Parsed(image=newer), ["y", ""], pdf=pdf))
    assert second.read_bytes() == newer and first.read_bytes() == G.JPG
    assert first != second and Path(old["note"]).read_bytes() == original
    assert linked(read(tmp_path, cfg, Parsed(), ["y", ""], pdf=pdf)) == second


def test_cancel_before_cost_does_not_translate(tmp_path):
    vault, _, cfg = R.setup_run(tmp_path)
    tx, calls = T.tr_reply()
    ui, _ = T.pick(cfg, tmp_path, tx, ("1", "n"))
    assert not calls and not cfg.dry_run_root.exists()
    assert "翻译" in ui.prompts[0] and "费用" in ui.prompts[0]


def test_explicit_translation_cancel_preserves_usage(tmp_path):
    vault, _, cfg = R.setup_run(tmp_path)
    tx, calls = T.tr_reply()
    T.pick(cfg, tmp_path, tx, ("t", "1", "n"))
    assert len(calls) == 1
    r = json.loads(next(cfg.data_dir.glob("jobs/*/receipt-*.json")).read_text("utf-8"))
    assert r["actual"]["judge"]["in"] == 120 and not r["actual"]["judge"]["priced"]
    assert "题名翻译" in r["reason"] and "未上传" in r["reason"] and "未调用模型" not in r["reason"]


LONG = [{"type": "text", "page_idx": 2, "text": ("a" * 999 + str(i))} for i in range(201)]


def test_decline_long_before_vision_or_writer(tmp_path):
    vault, _, cfg = R.setup_run(tmp_path)
    fake = Parsed(extra=LONG)
    with pytest.raises(realrun.Cancelled, match="分段"):
        read(tmp_path, cfg, fake, ["y", "n"], tx=lambda *a: pytest.fail("sent model request"))
    assert fake.uploaded and not cfg.dry_run_root.exists()
    assert list(cfg.data_dir.glob("jobs/*/mineru/extracted/*content_list.json"))


def test_long_pipeline_cost_and_progress(tmp_path):
    _, _, cfg = R.setup_run(tmp_path)
    writer = []
    base = R.topic_llm("existing", "认知与步态")

    def tx(url, headers, body, timeout):
        msg = json.loads(body)["messages"][-1]["content"]
        if "原文块：" in msg and "图表清单" in msg:
            writer.append(msg)
            if len(writer) > 1:
                bid = re.search(r"\[(b\d+)\|p3\|text\]", msg)[1]
                out = {"sections": {"s4": {"paragraphs": [{"text": "分段结果" + bid, "label": "INFERENCE",
                                                              "basis_block_ids": [bid]}]}}}
                return 200, json.dumps({"choices": [{"message": {"content": json.dumps(out)}}],
                                        "usage": {"prompt_tokens": 7, "completion_tokens": 3}}).encode()
        return base(url, headers, body, timeout)

    r = read(tmp_path, cfg, Parsed(extra=LONG), ["y", "y", ""], tx)
    assert len(writer) == r["extraction"]["chunks"] > 1
    assert r["actual"]["writer"]["in"] == len(writer) * 7
    assert "分段结果" in Path(r["note"]).read_text("utf-8")
    assert "[b206|p3|text]" in writer[-1]


@pytest.mark.parametrize("blocks", [[], [Block("text", 1, None, text="a" * 200001)]])
def test_empty_or_indivisible_block_fails_closed(blocks):
    with pytest.raises(Stop, match="正文|单个"):
        realrun.extract_v2(blocks, [], [], None, {})


def test_cancel_while_selecting_with_no_usage(tmp_path):
    _, _, cfg = R.setup_run(tmp_path)
    tx, _ = T.tr_reply(usage=(0, 0))

    def missing(*args):
        code, raw = tx(*args)
        body = json.loads(raw)
        del body["usage"]
        return code, json.dumps(body).encode()

    ui, _ = T.pick(cfg, tmp_path, missing, ("t", "q"))
    r = json.loads(next(cfg.data_dir.glob("jobs/*/receipt-*.json")).read_text("utf-8"))
    assert "用量未知" in ui.text and "题名翻译" in r["reason"]
    assert r["actual"]["judge"]["usage_unknown"] and not r["actual"]["judge"]["priced"]


def test_failed_second_chunk_does_not_publish_partial_note(tmp_path):
    _, _, cfg = R.setup_run(tmp_path)
    writer = []
    base = R.topic_llm("existing", "认知与步态")

    def tx(url, headers, body, timeout):
        if "图表清单" in json.loads(body)["messages"][-1]["content"]:
            writer.append(1)
            if len(writer) == 2:
                return 200, b'{"choices":[{"message":{"content":"bad json"}}],"usage":{"prompt_tokens":2,"completion_tokens":1}}'
        return base(url, headers, body, timeout)

    with pytest.raises(Stop, match="第 2/"):
        read(tmp_path, cfg, Parsed(extra=LONG), ["y", "y", ""], tx)
    receipt = json.loads(next(cfg.data_dir.glob("jobs/*/receipt-*.json")).read_text("utf-8"))
    assert receipt["actual"]["writer"]["in"] == 9 and not cfg.dry_run_root.exists()
    assert receipt["checkpoint"]["saved"]["writer"] == 1
    assert not list(cfg.data_dir.glob("jobs/*/checkpoints/*/writer-2.*.json"))


def test_conflicts_and_out_of_chunk_citations():
    from litreader.analysis import longpaper
    from litreader.analysis.validator_v2 import validate_v2
    blocks = [Block("text", i, None, text=f"人数 {v}", order=i) for i, v in enumerate((30, 45), 1)]
    pieces = longpaper.plan(blocks, max_chars=30)
    results = [{"facts": [{"field": "n", "label": "PAPER", "value": str(v), "block_id": f"b{i}",
                           "context": f"人数 {v}", "physical_page": i}],
                "sections": {"s4": {"paragraphs": [{"text": "人数 45", "label": "PAPER", "basis_block_ids": ["b2"]}]}}}
               for i, v in enumerate((30, 45), 1)]
    raw = longpaper.merge(results, pieces)
    verified = validate_v2(raw, blocks, [])
    assert not verified.facts and any("冲突" in u["item"] for u in verified.unknowns)
    assert len(verified.data["sections"]["s4"]["paragraphs"]) == 1
    assert any("本段以外" in r["reason"] for r in raw["_chunk_rejected"])


def test_crops_same_pdf_recut_parts_and_manual_changes(tmp_path):
    from litreader.permissions import Sandbox
    from litreader.vault.writer import VaultWriter
    w = VaultWriter(Sandbox(tmp_path))
    for name in ("Fig1-1", "Fig1-2", "Table2-1"):
        def store(data):
            return tmp_path / w.store_crop("_图表/A", "a" * 64, name, ".jpg", data)
        old, recut = store(b"a"), store(b"b")
        assert old != recut and old.read_bytes() == b"a" and store(b"b") == recut
        recut.write_bytes(b"manual")
        fresh = store(b"b")
        assert fresh != recut and recut.read_bytes() == b"manual"
        assert fresh.read_bytes() == b"b" and store(b"b") == fresh


def test_find_requires_explicit_flag(tmp_path, monkeypatch, capsys):
    _, _, cfg = R.setup_run(tmp_path)
    tx, calls = T.tr_reply()
    zt, _ = T.zot(tmp_path / "Zotero/storage")
    monkeypatch.setattr("litreader.zotero.client.ZoteroClient", lambda **kw: R.ZoteroClient(zt))
    monkeypatch.setattr("litreader.llm.client.urllib_transport", tx)
    args = ["--config", str(cfg.path), "find", "步态"]
    assert R.cli.main(args) == 0 and not calls
    assert "--translate" in capsys.readouterr().out
    assert R.cli.main([*args, "--translate"]) == 0 and len(calls) == 1
    assert T.GOOD[T.T_EN1] in capsys.readouterr().out


def test_bad_citation_or_empty_segment_stops_early(tmp_path):
    _, _, cfg = R.setup_run(tmp_path)
    base = R.topic_llm("existing", "认知与步态")
    writer = []

    def tx(url, headers, body, timeout):
        if "图表清单" in json.loads(body)["messages"][-1]["content"]:
            writer.append(1)
        # The fixture cites b1, which is only sent in the first segment.
        return base(url, headers, body, timeout)

    with pytest.raises(Stop, match="第 2/"):
        read(tmp_path, cfg, Parsed(extra=LONG), ["y", "y", ""], tx)
    assert len(writer) == 2 and not cfg.dry_run_root.exists()


def test_later_key_result_keeps_global_page_and_block():
    from litreader.analysis import longpaper
    from litreader.analysis.validator_v2 import validate_v2
    blocks = [Block("text", i, None, text=f"人数 {v}", order=i) for i, v in enumerate((30, 45), 1)]
    parts = [{"three_minute": {"key_result": {"text": f"人数 {v}", "label": "PAPER",
                                                "basis_block_ids": [f"b{i}"]}}}
             for i, v in enumerate((30, 45), 1)]
    merged = longpaper.merge(parts, longpaper.plan(blocks, max_chars=30))
    v = validate_v2(merged, blocks, [])
    assert v.data["three_minute"]["key_result"]["basis_block_ids"] == ["b1"]
    assert v.data["sections"]["s4"]["paragraphs"][0]["basis_block_ids"] == ["b2"]
