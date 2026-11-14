"""Build navigation aids without a model, retaining uncertainty in structural links."""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Sequence

from protoneo.core.aids import ObjectAid, ReferenceAid, SectionAid, SourceAids
from protoneo.core.canonical import canonical_json, sha256_hex
from protoneo.core.spec import Span
from protoneo.core.structure import SourceStructure
from protoneo.sources.aids.definitions import definitions
from protoneo.sources.aids.excerpts import citation, excerpts, sentences
from protoneo.sources.structure import build_structure
from protoneo.sources.structure_refs import in_references, reference_markers

VERSION = "extractive-4"


def _sections(spans: Sequence[Span], structure: SourceStructure) -> list[SectionAid]:
    by_id = {s.span_id: s for s in spans}
    headings = {h.span_id: h for h in structure.outline}
    groups: dict[str, list[Span]] = {}
    current = None
    for span in spans:
        if span.span_id in headings:
            current = span.span_id
            groups[current] = []
        elif current is not None and not in_references(span):
            groups[current].append(span)
    out = []
    for sid, body in groups.items():
        first = next((s for s in body if s.kind in ("paragraph", "list") and s.text.strip()), None)
        extract = None
        if first is not None:
            start, end = next(sentences(first.text))
            extract = citation(first, start, end)
        out.append(
            SectionAid(
                heading=headings[sid],
                citation=citation(by_id[sid]),
                excerpt=extract,
                body_span_count=len(body),
            )
        )
    return out


def _objects(spans: Sequence[Span], structure: SourceStructure) -> list[ObjectAid]:
    by_id = {s.span_id: s for s in spans}
    out = []
    for obj in structure.objects:
        content = excerpts(by_id[obj.span_id]) if obj.span_id in by_id else []
        caption = [c for sid in obj.caption_span_ids for c in excerpts(by_id[sid])]
        out.append(
            ObjectAid(
                object=obj,
                content=content,
                caption=caption,
                association="heuristic"
                if content and caption
                else "caption_only"
                if caption
                else "none",
            )
        )
    return out


def _references(spans: Sequence[Span], structure: SourceStructure) -> list[ReferenceAid]:
    by_id = {s.span_id: s for s in spans}
    counts = Counter(r.number for r in structure.references)
    out = []
    for ref in structure.references:
        mentions = [
            citation(by_id[sid], start, end)
            for sid in ref.cited_by
            for start, end in reference_markers(by_id[sid].text, ref.number or 0)
        ]
        out.append(
            ReferenceAid(
                reference=ref,
                citations=[c for sid in ref.span_ids for c in excerpts(by_id[sid])],
                mentions=mentions,
                resolution=(
                    "ambiguous"
                    if counts[ref.number] != 1
                    else "inferred"
                    if ref.number_inferred
                    else "explicit"
                ),
            )
        )
    return out


def build_aids(
    source_id: str, source_hash: str, spans: Sequence[Span], crops: Collection[str] = ()
) -> SourceAids:
    ordered = sorted(spans, key=lambda s: s.seq)
    if any(s.source_id != source_id for s in ordered):
        raise ValueError("aids cannot mix spans from different sources")
    structure = build_structure(source_id, ordered, crops)
    notation, glossary = definitions(ordered)
    limitations = [
        "Definitions are conservative pattern matches; an empty list does not prove absence.",
        "Section excerpts select opening sentences; they are not comprehensive summaries.",
        "Quote matching checks stored text, not interpretation or visual accuracy.",
        "Equation entries reproduce a relation, not a semantic definition of its symbols.",
        "Caption associations use proximity and remain unverified.",
        "Reference links cover numeric markers only; inferred numbering remains unverified.",
    ]
    if structure.dangling_markers:
        limitations.append(
            f"{len(structure.dangling_markers)} numeric reference markers are unresolved."
        )
    return SourceAids(
        source_id=source_id,
        source_hash=source_hash,
        version=VERSION,
        parsed_hash=sha256_hex(canonical_json([s.model_dump(mode="json") for s in ordered])),
        notation=notation,
        glossary=glossary,
        sections=_sections(ordered, structure),
        objects=_objects(ordered, structure),
        references=_references(ordered, structure),
        limitations=limitations,
    )
