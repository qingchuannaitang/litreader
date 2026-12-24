"""Per-reading recovery of validated model responses, never of a file write or user decision."""
from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .errors import Stop
from .llm.client import FallbackResult, run_chain

LABELS = {"study": "论文类型", "vision": "看图", "writer": "主笔分段", "cross": "图文核对", "wording": "措辞审查",
          "lens": "课题解读", "topic": "文件夹建议"}
ID = re.compile(r"\d{20}-[a-f0-9]{8}")


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def models(chain):
    # Store a digest only. Never read API keys to construct a cache key.
    return digest([asdict(p) for p in chain])


def pending(job: Path, requested=None):
    root = job / "checkpoints"
    if requested is not None:
        if not isinstance(requested, str) or not ID.fullmatch(requested):
            raise Stop("断点编号无效，请重新选择精读记录。")
        folder = root / requested
        if not folder.is_dir() or (folder / "complete").exists():
            raise Stop("这次精读的断点已完成或不可用。请在历史库查看最新记录。")
        return folder
    latest = max((p for p in root.glob("*") if ID.fullmatch(p.name) and p.is_dir()), default=None)
    return latest if latest and not (latest / "complete").exists() else None


def inventory(folder):
    if not folder:
        return {}
    counts = Counter()
    for name in {p.name.split(".", 1)[0] for p in folder.glob("*.json")}:
        kind = name.split("-")[0]
        if kind in LABELS:
            counts[kind] += 1
    return dict(counts)


def describe(counts):
    if not isinstance(counts, dict):
        return ""
    return "、".join(f"{title} {counts[k]} 项" for k, title in LABELS.items() if counts.get(k))


class Session:
    def __init__(self, job, identity, folder, ui, confirm):
        self.ui, self.confirm = ui, confirm
        self.folder = folder or job / "checkpoints" / (datetime.now().strftime("%Y%m%d%H%M%S%f") + "-" + uuid.uuid4().hex[:8])
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.identity = identity
        self.template = None
        self.project = None
        self.report = {"id": self.folder.name, "resumed": bool(folder), "saved": {}, "reused": {}, "called": {}}
        self.approved = set()

    def step(self, kind, index=0):
        return Step(self, kind, index)

    def count(self, key, kind):
        counts = self.report[key]
        counts[kind] = counts.get(kind, 0) + 1

    def complete(self):
        (self.folder / "complete").touch()


class Step:
    """Drop-in run_chain callable. The owning stage commits only after its own validation."""
    def __init__(self, session, kind, index):
        self.session, self.kind = session, kind
        self.name = f"{kind}-{index}"
        self.label = LABELS[kind] + (f" {index}" if index else "")
        self.hit = False
        self.result = None

    def __call__(self, chain, messages, transport, env):
        s = self.session
        scope = [1, s.identity, self.name, models(chain), messages]
        if self.kind != "study":
            scope.append(s.template)
        if self.kind == "lens":
            scope.append(s.project)
        self.key = digest(scope)
        self.path = s.folder / f"{self.name}.{self.key}.json"
        if s.report["resumed"]:
            try:
                record = json.loads(self.path.read_text("utf-8"))
                data = record["data"]
                if (record["checksum"] == digest([self.key, data]) and isinstance(data["text"], str)
                        and any(p.id == data["provider"] and p.model == data["model"] for p in chain)):
                    self.hit = True
                    s.count("reused", self.kind)
                    s.ui.say(f"✓ 复用{self.label}，本次不调用模型。")
                    return FallbackResult(data["text"], data["model"], data["provider"])
            except (ValueError, KeyError, OSError, TypeError):
                pass
            if self.kind not in s.approved and any(s.folder.glob(self.name + ".*.json")):
                s.confirm(self.label, LABELS[self.kind])
                s.approved.add(self.kind)
            s.ui.say(f"… {self.label}没有匹配的断点，将调用模型。")
        s.count("called", self.kind)
        self.result = run_chain(chain, messages, transport, env)
        return self.result

    def finish(self, info, valid):
        if self.hit:
            info.update(cached=True, usage={})
            return
        if not valid or self.result is None:
            return
        r = self.result
        data = {"text": r.text, "provider": r.provider_used, "model": r.model_used}
        # Replaying the raw answer re-runs the same citation and wording checks on every attempt.
        try:
            doc = json.dumps({"data": data, "checksum": digest([self.key, data])}, ensure_ascii=False)
            tmp = self.path.with_suffix("." + uuid.uuid4().hex + ".tmp")
            with tmp.open("x", encoding="utf-8") as out:
                out.write(doc)
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp, self.path)
            self.session.count("saved", self.kind)
        except (OSError, UnicodeError):
            self.session.ui.say(f"⚠ {self.label}断点保存失败，下次可能需要重新调用。")
