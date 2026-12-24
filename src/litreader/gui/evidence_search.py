"""Read-only, in-memory search across completed local evidence archives."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from ..analysis import quote_translation
from . import comparison, evidence, history


@dataclass
class Version:
    run: dict
    paper: tuple
    project: str
    number: int
    issue: str = ""
    hits: list[Hit] = field(default_factory=list, repr=False, compare=False)

    @property
    def source(self):
        run = self.run
        date = run["when"].replace("T", " ")[:19] or "日期未知"
        digest = run["identity"].get("pdf_sha256") or run.get("pdf_sha_after")
        project = run["project_title"] or run["project_id"] or "未关联课题"
        if run["project_version"]:
            project += f" v{run['project_version']}"
        pdf = "PDF " + digest[:8] if digest else "PDF 版本未知"
        return f"{project}　·　第 {self.number} 次精读　·　{date}　·　{pdf}"


@dataclass(frozen=True)
class Hit:
    version: Version
    entry: evidence.Entry
    title: str
    translation: str
    fields: str


@dataclass
class Index:
    versions: list[Version] = field(default_factory=list)
    skipped: int = 0


def scan(data_dir):
    rows, skipped = history.read(data_dir)
    complete = [run for run in rows if run["status_code"] == history.DONE]
    numbers = Counter(history.group_key(run) for run in complete)
    index = Index(skipped=skipped)
    translations = {}
    for run in complete:
        key = history.group_key(run)
        version = Version(run, key, history.project_key(run), numbers[key])
        numbers[key] -= 1
        index.versions.append(version)
        facts, pending, message = evidence.load(run)
        for entry in facts:
            if entry.value.upper() == "UNKNOWN":
                continue
            if entry.excerpt not in translations:
                translations[entry.excerpt] = quote_translation.lookup(data_dir, entry.excerpt)
            alias = re.sub(r"[- ]+", "_", entry.field.lower())
            title = comparison.ALIASES.get(alias, entry.title)
            fields = " ".join(dict.fromkeys((title, entry.title, entry.field, entry.value)))
            version.hits.append(Hit(version, entry, title, translations[entry.excerpt], fields))
        if not version.hits:
            version.issue = message or ("仅有待复核项或缺少可确认的页码。" if pending else "没有可定位的事实摘录。")
    return index


def select(index, project="", year="", latest=False):
    """Choose versions BEFORE text matching, including ones with missing evidence."""
    selected, seen = [], set()
    for v in index.versions:
        if (project and v.project != project) or (year and year != v.run["row"]["year"]):
            continue
        if latest and v.paper in seen:
            continue
        seen.add(v.paper)
        selected.append(v)
    return selected


def patterns(query):
    """Literal AND terms. Whole numbers must not match fragments of other numbers."""
    terms = list(dict.fromkeys(query.split()))
    result = []
    for term in terms:
        value = re.escape(term)
        number = re.fullmatch(r"([+\-−]?)(\d+(?:\.\d+)?|\.\d+)([%％]?)", term)
        if number:
            sign, digits, percent = number.groups()
            sign = "[-−]" if sign in ("-", "−") else re.escape(sign)
            # Keep decimal fractions and thousands groups together. Do not change the excerpt.
            start = r"(?<!\d)(?<!\.)" + (r"(?<!\d,)" if len(digits.split(".")[0]) == 3 else "")
            end = r"\s*[%％]" if percent else r"(?!\d|\.\d|,\d{3}\b)"
            value = start + sign + re.escape(digits) + end
        result.append(re.compile(value, re.IGNORECASE))
    return result


def search(versions, terms, scope="all", field_name=""):
    """Show one match from each paper first. Never join terms from different facts."""
    first, rest, seen = [], [], set()
    for version in versions:
        for hit in version.hits:
            if field_name and field_name != hit.title:
                continue
            texts = {"fields": hit.fields, "original": hit.entry.excerpt, "translation": hit.translation}
            sources = texts.values() if scope == "all" else (texts[scope],)
            if scope == "translation" and not hit.translation:
                continue
            if not all(any(term.search(text) for text in sources) for term in terms):
                continue
            (rest if version.paper in seen else first).append(hit)
            seen.add(version.paper)
    return first + rest, len(first)
