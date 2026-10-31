"""Deterministic extraction of a ``VenueProfile`` from a call for papers.

The CFP arrives as HTML (fetched or saved) or as Markdown or plain text. HTML
is flattened to light Markdown that keeps headings, list items and bold run-in
labels, because those carry the structure the extraction reads: track names,
the submission rules list and the list of aspects the PC assesses. Ported from
``apps/paper_review/conference.py`` with the 11-page default removed: a CFP
that states no page limit yields ``None``.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import httpx

from apps.review.programs.models import VenueProfile
from protoneo.sdk import NotFound, ValidationFailed

__all__ = ["extract_venue", "html_to_text", "load_cfp"]

_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "eighteen": 18, "twenty": 20,
}  # fmt: skip
_NUM = r"\d{1,2}|" + "|".join(_NUMBERS)
_PAGES = re.compile(
    rf"\b(?P<num>{_NUM})\b(?:\s*\(\s*(?P<paren>\d{{1,2}})\s*\))?(?:[\s-]+[\w.-]+){{0,4}}?[\s-]+pages?\b",
    re.I,
)
_LIMIT_CUE = re.compile(r"exceed|up to|maximum|at most|limit|no more than|not be longer", re.I)
_REFS_OUT = re.compile(
    r"no page limit for references|excluding (?:the )?references|references (?:do not count|"
    r"are not included|are excluded|not included)|not including references",
    re.I,
)
_REFS_IN = re.compile(r"including (?:the )?references|references (?:count|are included)", re.I)
_REF_LINK = re.compile(
    r"referenc[^.]*\b(?:doi|digital object identifier)\b[^.]*\b(?:link|url)\b", re.I
)
_REF_ALL_AUTHORS = re.compile(r"referenc[^.]*\ball (?:the )?authors?(?: names)?\b", re.I)
_DOUBLE_BLIND = re.compile(r"double[- ](?:anonymous|blind)|dual[- ]anonymous", re.I)
_TOPIC_CUE = re.compile(r"topics? of interest|topic areas|\btracks?\b|areas of interest", re.I)
_TOPIC_HEADING = re.compile(r"^#+\s+.*\b(topic|scope|areas|tracks?)\b", re.I)
_RUN_IN = re.compile(r"^\*\*\s*([^*]{2,90}?)\s*:?\s*\*\*\s*:?\s*(\S.*)$")
_ASPECT_CUE = re.compile(r"\baspects?\b|will (?:assess|evaluate)|evaluated on|judged on", re.I)
_SUBMIT_HEADING = re.compile(r"^#+\s+.*(submi|format|guideline|instruction)", re.I)
_RULE_CUE = re.compile(r"\bpages?\b|referenc|appendi|supplement|anonym|identity", re.I)
_LIST = re.compile(r"^(?:[-*]|\d+[.)])\s+")
_EMPHASIS = re.compile(r"\*+")


async def load_cfp(ref: str, *, transport: httpx.AsyncBaseTransport | None = None) -> str:
    """The CFP at ``ref`` (an http(s) URL or a file) as light Markdown."""
    if ref.startswith(("http://", "https://")):
        try:
            async with httpx.AsyncClient(
                transport=transport, follow_redirects=True, timeout=30
            ) as client:
                resp = await client.get(ref)
        except httpx.HTTPError as exc:
            raise ValidationFailed(
                f"could not fetch the CFP {ref}: {type(exc).__name__}",
                errors=[f"cfp_url: unreachable ({type(exc).__name__})"],
            ) from exc
        if resp.status_code != 200:
            raise ValidationFailed(
                f"fetching the CFP {ref} returned HTTP {resp.status_code}",
                errors=[f"cfp_url: HTTP {resp.status_code}"],
            )
        is_html = "html" in resp.headers.get("content-type", "") or "<html" in resp.text[:2000]
        return html_to_text(resp.text) if is_html else resp.text
    path = Path(ref).expanduser()
    if not path.is_file():
        raise NotFound(f"CFP file not found: {path}")
    text = path.read_text(encoding="utf-8", errors="replace")
    return html_to_text(text) if path.suffix.lower() in (".html", ".htm") else text


class _Flatten(HTMLParser):
    _BLOCKS = frozenset({"p", "div", "tr", "ul", "ol", "table", "section", "td", "blockquote"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self._buf: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag in self._BLOCKS:
            self._flush()
        elif tag == "li":
            self._flush()
            self._buf.append("- ")
        elif re.fullmatch(r"h[1-6]", tag):
            self._flush()
            self._buf.append("#" * int(tag[1]) + " ")
        elif tag in ("strong", "b"):
            self._buf.append("**")
        elif tag in ("em", "i"):
            self._buf.append("*")
        elif tag == "br":
            self._buf.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip = max(0, self._skip - 1)
        elif tag in self._BLOCKS or tag == "li" or re.fullmatch(r"h[1-6]", tag):
            self._flush()
        elif tag in ("strong", "b"):
            self._buf.append("**")
        elif tag in ("em", "i"):
            self._buf.append("*")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._buf.append(data)

    def _flush(self) -> None:
        line = re.sub(r"\s+", " ", "".join(self._buf)).strip()
        self._buf = []
        if line.lstrip("#-* ").strip("* "):
            self.lines.append(line)


def html_to_text(html: str) -> str:
    """Light Markdown from HTML: one line per block, ``#`` headings, ``-`` list items."""
    parser = _Flatten()
    parser.feed(html)
    parser.close()
    parser._flush()
    return "\n".join(parser.lines)


def extract_venue(text: str, *, name: str | None = None) -> VenueProfile:
    """The venue profile a CFP states. Every field comes from the text by rule."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    rules = _submission_rules(lines)
    rule_text = " ".join(rules) or text
    return VenueProfile(
        name=name or _venue_name(lines),
        page_limit=_page_limit(rule_text) or _page_limit(text),
        references_count_toward_limit=_references_count(rule_text + " " + text),
        double_blind=bool(_DOUBLE_BLIND.search(text)),
        references_need_link=bool(_REF_LINK.search(rule_text)),
        references_need_all_authors=bool(_REF_ALL_AUTHORS.search(rule_text)),
        topics=_topics(lines),
        assessment_aspects=_aspects(lines),
        submission_rules=rules,
    )


def _plain(line: str) -> str:
    return _EMPHASIS.sub("", _LIST.sub("", line)).replace("\xa0", " ").strip()


def _venue_name(lines: list[str]) -> str:
    for line in lines:
        if line.startswith("# "):
            name = re.sub(r"(?i)\bcall for (papers|proposals|submissions)\b", "", _plain(line[2:]))
            if name.strip(" -:"):
                return name.strip(" -:")
    return "Imported venue"


def _page_limit(text: str) -> int | None:
    for m in _PAGES.finditer(text):
        before = text[max(0, m.start() - 40) : m.start()]
        if not _LIMIT_CUE.search(before + m.group(0)):
            continue
        raw = m.group("paren") or m.group("num")
        return int(raw) if raw.isdigit() else _NUMBERS[raw.lower()]
    return None


def _references_count(text: str) -> bool:
    if _REFS_OUT.search(text):
        return False
    return bool(_REFS_IN.search(text))


def _topics(lines: list[str]) -> list[str]:
    """Run-in labelled paragraphs after a topics cue (tracks), else a listed topics section."""
    found: list[str] = []
    active = False
    for line in lines:
        if line.startswith("#"):
            if found:
                break
            active = False
            continue
        run_in = _RUN_IN.match(line)
        if active and run_in:
            found.append(f"{_plain(run_in.group(1))}: {_plain(run_in.group(2))}")
        elif not run_in and _TOPIC_CUE.search(line):
            active = True
    return found or _listed_topics(lines)


def _listed_topics(lines: list[str]) -> list[str]:
    found: list[str] = []
    active = False
    for line in lines:
        if line.startswith("#"):
            if found:
                break
            active = bool(_TOPIC_HEADING.match(line))
        elif active and _LIST.match(line):
            found.append(_plain(line))
    return found


def _aspects(lines: list[str]) -> list[str]:
    """The list that follows a line naming the aspects or criteria the PC assesses."""
    for i, line in enumerate(lines):
        if _LIST.match(line) or not _ASPECT_CUE.search(line):
            continue
        items: list[str] = []
        for nxt in lines[i + 1 :]:
            if not _LIST.match(nxt):
                break
            items.append(_plain(nxt))
        if items:
            return items
    return []


def _submission_rules(lines: list[str]) -> list[str]:
    """Statements about length, references, appendices and anonymity in the submission section."""
    rules: list[str] = []
    active = False
    for line in lines:
        if line.startswith("#"):
            active = bool(_SUBMIT_HEADING.match(line))
            continue
        if active and _RULE_CUE.search(line):
            rules.append(_plain(line))
    return rules
