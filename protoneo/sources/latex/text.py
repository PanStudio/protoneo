"""LaTeX fragments to readable plain text with ``pylatexenc`` (D-21).

``Converter`` wraps ``LatexNodes2Text`` with three additions. Simple project
macros from ``\\newcommand``, ``\\renewcommand``, ``\\providecommand`` and
parameterless ``\\def`` are expanded. Citation and reference commands become
``[cite:key]`` and ``[ref:label]`` markers. A macro neither ``pylatexenc``
nor the project defines stays visible as raw LaTeX (with its braced
arguments) and is counted in ``failures``. Inline math is kept verbatim.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from typing import Any

from pylatexenc import latex2text, latexwalker, macrospec

__all__ = ["Converter", "MacroDef", "collect_macros", "braced"]

MacroDef = tuple[int, str]

_MAX_EXPANSION_DEPTH = 8
_NEWCOMMAND_RE = re.compile(
    r"\\(?:re|provide)?newcommand\*?\s*(?:\{\s*\\([A-Za-z@]+)\s*\}|\\([A-Za-z@]+))\s*(?:\[(\d)\])?"
)
_DEF_RE = re.compile(r"\\def\s*\\([A-Za-z@]+)\s*(?=\{)")
_CITE_RE = re.compile(r"\\[A-Za-z]*cite[a-z]*\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}")
_REF_RE = re.compile(r"\\(?:eq|auto|c|C|page|name)?ref\*?\s*\{([^}]*)\}")
_SPACE_RE = re.compile(r"[ \t\u00a0]+")

# Layout and labelling macros pylatexenc does not know, with how many braced arguments to drop.
_DISCARD: dict[str, str] = {
    "label": "{", "centering": "", "noindent": "", "newpage": "", "clearpage": "",
    "toprule": "", "midrule": "", "bottomrule": "", "hline": "", "cline": "{",
    "small": "", "footnotesize": "", "scriptsize": "", "normalsize": "", "large": "",
    "Large": "", "tiny": "", "em": "", "bf": "", "it": "", "newblock": "", "appendix": "",
    "bibliographystyle": "{", "bibliography": "{", "addbibresource": "{",
    "printbibliography": "", "caption": "[{", "includegraphics": "[{", "tableofcontents": "",
    "vfill": "", "hfill": "", "maketitle": "", "linewidth": "", "textwidth": "",
    "columnwidth": "", "nocite": "{",
}  # fmt: skip
_PASS: dict[str, str] = {"texttt": "{", "textsf": "{", "mbox": "{", "textnormal": "{",
                         "underline": "{", "textup": "{"}  # fmt: skip
_WORDS: dict[str, str] = {"LaTeX": "LaTeX", "TeX": "TeX", "etal": "et al.", "ie": "i.e.",
                          "eg": "e.g.", "S": "§"}  # fmt: skip


def braced(text: str, start: int) -> tuple[str, int] | None:
    """The contents of the brace group opening at or after ``start``, and the index after it."""
    i = start
    while i < len(text) and text[i].isspace():
        i += 1
    if i >= len(text) or text[i] != "{":
        return None
    depth = 0
    for j in range(i, len(text)):
        ch = text[j]
        if ch == "\\":
            continue
        if ch == "{" and (j == 0 or text[j - 1] != "\\"):
            depth += 1
        elif ch == "}" and text[j - 1] != "\\":
            depth -= 1
            if depth == 0:
                return text[i + 1 : j], j + 1
    return None


def collect_macros(preamble: str) -> dict[str, MacroDef]:
    """Project macros as ``name -> (argument count, body)``. Optional-argument defaults are not
    supported: such a macro is defined with its mandatory arguments only."""
    found: dict[str, MacroDef] = {}
    for match in _NEWCOMMAND_RE.finditer(preamble):
        body = braced(preamble, match.end())
        if body is not None:
            found[match.group(1) or match.group(2)] = (int(match.group(3) or 0), body[0])
    for match in _DEF_RE.finditer(preamble):
        body = braced(preamble, match.end())
        if body is not None:
            found.setdefault(match.group(1), (0, body[0]))
    return found


def _markers(latex: str) -> str:
    def cite(match: re.Match[str]) -> str:
        keys = [k.strip() for k in match.group(1).split(",") if k.strip()]
        return " ".join(f"[cite:{k}]" for k in keys)

    return _REF_RE.sub(lambda m: f"[ref:{m.group(1).strip()}]", _CITE_RE.sub(cite, latex))


class _Nodes2Text(latex2text.LatexNodes2Text):  # type: ignore[misc]
    """Unknown macros stay raw with the braced groups that follow them, and are counted."""

    def __init__(self, failures: Counter[str], **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._failures = failures

    def _unknown(self, node: Any) -> bool:
        return bool(
            node.isNodeType(latexwalker.LatexMacroNode)
            and self.latex_context.get_macro_spec(node.macroname) is None
        )

    def macro_node_to_text(self, node: Any) -> str:
        if self._unknown(node):
            self._failures[node.macroname] += 1
            return "\\" + str(node.macroname)
        return str(super().macro_node_to_text(node))

    def nodelist_to_text(self, nodelist: Any) -> str:
        parts: list[str] = []
        raw_end = -1
        prev: Any = None
        for node in nodelist:
            if node.isNodeType(latexwalker.LatexGroupNode) and node.pos == raw_end:
                parts.append(str(node.latex_verbatim()))
                raw_end = node.pos + node.len
                continue
            if prev is not None and self._is_bare_macro_node(prev) and node.isNodeType(
                latexwalker.LatexCharsNode
            ):
                parts.append(str(prev.macro_post_space))
            parts.append(str(self.node_to_text(node)))
            raw_end = node.pos + node.len if self._unknown(node) else -1
            prev = node
        return "".join(parts)


def _strip_braces(latex: str) -> str:
    return latex[1:-1] if latex.startswith("{") and latex.endswith("}") else latex


class Converter:
    """Converts LaTeX fragments of one project to plain text. Not thread-safe."""

    def __init__(self, macros: dict[str, MacroDef] | None = None) -> None:
        self.failures: Counter[str] = Counter()
        self._depth = 0
        user = macros or {}
        self._walker_db = latexwalker.get_default_latex_context_db()
        walker_specs = [macrospec.MacroSpec(n, a) for n, a in (_DISCARD | _PASS).items()]
        # The text renderer expects both arguments of bibliography hyperlinks.
        walker_specs.append(macrospec.MacroSpec("href", "{{"))
        walker_specs += [macrospec.MacroSpec(n, "{" * k) for n, (k, _) in user.items()]
        self._walker_db.add_context_category("protoneo", macros=walker_specs, prepend=True)
        text_db = latex2text.get_default_latex_context_db()
        text_specs = [latex2text.MacroTextSpec(n, discard=True) for n in _DISCARD]
        text_specs += [latex2text.MacroTextSpec(n, discard=False) for n in _PASS]
        text_specs += [latex2text.MacroTextSpec(n, simplify_repl=w) for n, w in _WORDS.items()]
        text_specs += [
            latex2text.MacroTextSpec(n, simplify_repl=self._expander(body))
            for n, (_, body) in user.items()
        ]
        text_db.add_context_category("protoneo", macros=text_specs, prepend=True)
        self._l2t = _Nodes2Text(self.failures, latex_context=text_db, math_mode="verbatim")

    def nodes(self, latex: str) -> list[Any]:
        walker = latexwalker.LatexWalker(
            latex, latex_context=self._walker_db, tolerant_parsing=True
        )
        nodelist, _, _ = walker.get_latex_nodes()
        return list(nodelist or [])

    def _expander(self, body: str) -> Callable[..., str]:
        def expand(n: Any, l2tobj: Any) -> str:
            argd = n.nodeargd.argnlist if n.nodeargd is not None else []
            text = body
            for k, arg in enumerate(argd, start=1):
                value = _strip_braces(str(arg.latex_verbatim())) if arg is not None else ""
                text = text.replace(f"#{k}", value)
            if self._depth >= _MAX_EXPANSION_DEPTH:
                self.failures[str(n.macroname)] += 1
                return str(n.latex_verbatim())
            self._depth += 1
            try:
                return str(l2tobj.nodelist_to_text(self.nodes(text)))
            finally:
                self._depth -= 1

        return expand

    def to_text(self, latex: str) -> str:
        """Readable text of a fragment on one line, with citation and reference markers."""
        rendered = self._l2t.nodelist_to_text(self.nodes(_markers(latex)))
        return " ".join(str(rendered).split())
