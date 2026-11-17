"""The judge's prompt: what an audit of a finished review checks and how it reports.

The audit asks whether each statement follows from the paper, not only whether a quote
matches; whether each demand fits the claims the paper makes; whether the review credits
what the work contributes; and whether it reads as plain technical prose. It never
rewards a criticism for naming an extra experiment. A judge that cannot see a figure
says so instead of calling a value the review attributes to it wrong.
"""

from __future__ import annotations

import re

__all__ = [
    "COMMITTEE",
    "FORM",
    "SCORES",
    "STRENGTHS_ONLY",
    "SYSTEM",
    "TASK",
    "TYPES",
    "VERDICT",
]

SCORES = (
    "grounded", "entailed", "proportionate", "fair_credit", "specific", "clear", "calibrated",
    "one_voice", "non_redundant",
)  # fmt: skip
TYPES = (
    "factual_error", "unsupported", "unentailed", "overclaim", "disproportionate",
    "unfair_credit", "boilerplate", "panel_leak", "score_mismatch", "missed_issue",
    "redundant", "cannot_verify", "other",
)  # fmt: skip

SYSTEM = (
    "You are the program chair of {venue}. You audit one program committee member's review "
    "before it is released. You are fair to the authors and to the reviewer, and you check "
    "every factual statement and every inference in the review against the paper. Answer "
    "with JSON only."
)
TASK = """Audit the review below against the paper.

Scores (1 worst, 5 best):
- grounded: every factual statement about the paper is true of the paper.
- entailed: each conclusion the review draws follows from what it cites, with the \
authors' qualifiers and contrary evidence kept. A hypothesis the paper states as a \
hypothesis is not a claim it failed to prove; two numbers over different populations, \
metrics or boundaries are not a contradiction.
- proportionate: each demand fits the claims the paper makes and the program's criteria. \
Optional extensions, extra baselines or larger studies are offered as optional, not made \
conditions, unless a central claim needs them. Naming an experiment is not a merit in \
itself.
- fair_credit: the review recognizes what the work actually contributes, specifically and \
without ceremonial praise, including measurements, integrations and negative results.
- specific: points name sections, figures, tables, numbers or quoted phrases.
- clear: plain sentences a reader in the field follows on first reading; no stock \
openings or closings, jargon chains or one template repeated across sections.
- calibrated: the prose agrees with the ratings. Read each rating by its label; a higher \
value is not always worse or better, the label says. A rating below the top does not need \
a flaw; it needs a reason the review gives.
- one_voice: it reads as one reviewer's own review, with no mention of other reviewers, a \
panel, a deliberation, a vote, a split, models or tooling. A section for the committee only \
may say how firm the assessment is and what stayed open; that is not a leak.
- non_redundant: each section answers its own question instead of repeating another.
{form}{verdict}
findings: every problem you find, most severe first, at most {max_findings}. Types:
- factual_error: the review states something the paper's text contradicts.
- unsupported: the review states something about the paper that the paper does not say.
- unentailed: the quote is right but the conclusion drawn from it does not follow, or \
drops a qualifier, a control or a caveat the paper states.
- overclaim: a criticism or praise stronger than the evidence. Hedged wording such as "I am \
not certain whether" is how the reviewer states doubt and is not a problem by itself.
- disproportionate: a demand beyond what the paper's claims need, or an optional extension \
presented as a condition.
- unfair_credit: a contribution the paper shows is missing from the review, or credited \
for something the paper does not show.
- boilerplate: generic text that would fit any paper.
- panel_leak: mentions other reviewers, a panel, a deliberation, a vote, a split, models or \
tooling.
- score_mismatch: prose that contradicts a rating.
- missed_issue: a major problem the paper's own text shows that the review does not raise. \
Quote the passage that shows it; without one, do not report it.
- redundant: a section that repeats another section instead of answering its own question.
- cannot_verify: a statement you cannot check with what you were given, such as a value \
shown only in a figure. This is not an error finding.
- other.
For each finding copy review_excerpt exactly from the review (at most 200 characters; \
empty only for missed_issue). When the paper settles the finding, give the span marker \
(such as s:12) and copy source_quote exactly from that span (at most 200 characters); \
otherwise leave both empty.
Each figure appears as its caption and a marker: the machine description of the picture \
is withheld, because such descriptions misread bars, values and labels. You cannot see the \
figures, so never state what one shows beyond its caption and the text. A span the paper's \
note marks as a decoded equation is a machine's reading too. Settle a finding with the \
paper's text, a caption or a table. A review statement about a figure that neither the \
text nor the caption settles is cannot_verify and minor, never factual_error or \
unsupported.

=== PAPER ===
{source}

=== REVIEW ===
{review}
"""
VERDICT = """verdict: the {title} you would give from the paper alone, one of {levels}, \
whether you agree with the review's rating, and one sentence why. It is advisory and \
changes nothing in the review.
"""

FORM = """The venue's review form. Audit each answer against its own question; the \
review answers only the questions below, so a question the form does not ask is not missing.
{questions}

"""
COMMITTEE = re.compile(r"committee only|only the committee|for the committee", re.I)
STRENGTHS_ONLY = (
    "The form asks for no weaknesses, so the review can state the limits behind its rating "
    "only inside its strengths. A limit stated with a strength is right there, not a mixed "
    "section; judge whether the limits it states explain the rating. A missed_issue here is "
    "a limit of a strength the review states, or one its rating needs: copy that strength's "
    "sentence, or the rating, as review_excerpt. A problem with a result the review never "
    "praises is not missing from this form.\n"
)
