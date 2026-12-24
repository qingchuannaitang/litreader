"""Read-only history of local runs. A paper may have many PDFs and many readings of the same PDF."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from . import runner

DONE = "DRY_RUN_COMPLETE"


def group_key(run):
    key = runner.paper_key(run)
    if key.startswith("item:"):
        return (run["identity"].get("library") or "users/0", key)
    # Two cancelled selections may have identical queries but no known paper.
    return ("local", key if run.get("note") else run["receipt"])


@dataclass
class Group:
    key: tuple
    runs: list[dict]

    @property
    def preferred(self):
        return next((r for r in self.runs if r["status_code"] == DONE), self.runs[0])

    def timeline(self):
        first = self.preferred
        return [first, *(run for run in self.runs if run is not first)]


def _keywords(run):
    row, p = run["row"], run["paper"]
    return " ".join(str(x) for x in (
        row["title"], row["title_en"], row["meta"], p.get("first_author"), run["topic"],
        run["project_title"], run["project_id"], run["identity"].get("doi"),
        run["identity"].get("attachment_key"), run["query"]) if x).casefold()


def read(data_dir):
    skipped = []
    rows = runner.recent_receipts(data_dir, limit=None, skipped=skipped)
    # Legacy filenames can use ISO separators. Prefer the time recorded inside each receipt.
    for r in rows:
        r["when"] = r["finished"] or r["started"] or ""
        r["keywords"] = _keywords(r)
    rows.sort(key=lambda r: (r["when"], Path(r["receipt"]).name), reverse=True)
    return rows, len(skipped)


def project_key(run):
    if run["project_id"]:
        return "id:" + run["project_id"]
    if run["project_title"]:
        return "title:" + run["project_title"]
    return "none"


def projects(rows):
    # Project IDs remain stable across renames. Display the newest name and distinguish collisions.
    titles = {}
    for run in rows:
        titles.setdefault(project_key(run), run["project_title"] or run["project_id"] or "未关联课题")
    counts = Counter(titles.values())
    return sorted((f"{title} · {key[3:]}" if counts[title] > 1 and key.startswith("id:") else title, key)
                  for key, title in titles.items())


def groups(rows, text="", year="", project="", status=""):
    words = text.casefold().split()
    found = {}
    for run in rows:
        if year and run["row"]["year"] != year:
            continue
        if project and project_key(run) != project:
            continue
        if status and run["status_code"] != status:
            continue
        if not all(word in run["keywords"] for word in words):
            continue
        found.setdefault(group_key(run), []).append(run)
    return [Group(k, items) for k, items in found.items()]


def available(path):
    try:
        return bool(path and Path(path).is_file())
    except (ValueError, OSError):
        return False
