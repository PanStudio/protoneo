# Changelog

## v0.3.0 — 2026-09-26

- Review and Write share the redesigned local-first UI, with subscription login and improved LaTeX project preservation.
- All development, build, check, and installation commands use uv, including the pinned frontend toolchain.
- Clean builds produce wheels and source distributions with built-in apps, prompts, migrations, and static assets. Installation checks exercise both artifacts outside the checkout, plus uv tool installation and removal.
- Centralized server configuration and data paths, transactional migrations, data-root locking, and interrupted report handling improve local operation.
- Added the ProtoNeo SVG mark and matching favicon and touch icons.
- AI-text estimate, a standalone source tool. Every source gets a 0–100 likelihood that a model wrote or edited its prose, with a confidence and a band, computed once at parse and cached per parse. An AI-use statement decides it and is quoted with its vendors and scope (text, code, method). Without one, the estimate rests on how eight pattern families recur across the whole text: stock vocabulary and phrases, signposts, semicolon and colon elaboration, "not X but Y" contrast, participial tails, a low passive-voice share and uniform sentence length. Each is measured as a rate against human and model reference levels and discounted when it sits in only a few sections. Style alone stays at or below 85. The report adds per-family signals with examples, a per-section heatmap, the densest passages and its limits. It is available as `GET /api/v1/sources/{id}/ai-text`, as `POST /api/v1/ai-text` for pasted text, as `protoneo ai-text FILE|SOURCE_ID|-` (PDF, text or Markdown) and as the reading room's "AI text" tab and its off-by-default "AI-typical passages" layer, before, during or after any run. It is a hint for the human only: no score, panel prompt or ledger event reads it, and AI use never counts against a paper. At launch, a note under the panel says what cloud seats mean given what the authors disclosed (local models stay the default; any model is the reviewer's call). The paper anatomy that compliance uses moves to the kernel as `protoneo.sources.anatomy` (`DocumentAnatomy`, exported through `protoneo.sdk`).
- Intake compliance adds a `consistency` check: a count stated with two values, and an abstract number found nowhere else. The panel confirms each as a lead. Compliance no longer estimates AI writing; stored results that do keep loading, stay hidden from the panel, and are rerun.

### Picking up development

Use `uv sync --locked`, then `uv run --locked scripts/check.py`. Build release artifacts with `uv run --locked scripts/build_package.py` and verify them with `uv run --locked scripts/check_install.py`. Start the app with `uv run --locked protoneo serve`; `protoneo data` identifies its data root. Existing user data is retained across package uninstall.

Older review runs can appear under **Runs** without a corresponding entry in **Review**. Do not reset the database to make that list match.

Remaining priorities: complete legacy removal, validate historical persistence upgrades, strengthen Review provenance and exports, harden Write workspace boundaries and rollback, and finish frontend lifecycle alignment. This release is a working checkpoint, not completion of that roadmap.
