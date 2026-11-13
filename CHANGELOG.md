# Changelog

## v0.3.0 — 2026-09-26

- Review and Write share the redesigned local-first UI, with subscription login and improved LaTeX project preservation.
- All development, build, check, and installation commands use uv, including the pinned frontend toolchain.
- Clean builds produce wheels and source distributions with built-in apps, prompts, migrations, and static assets. Installation checks exercise both artifacts outside the checkout, plus uv tool installation and removal.
- Centralized server configuration and data paths, transactional migrations, data-root locking, and interrupted report handling improve local operation.
- Added the ProtoNeo SVG mark and matching favicon and touch icons.
- Intake compliance adds two integrity checks. `ai_writing` scores AI-written or AI-edited prose 0–100 with a confidence: an AI-use statement in the paper decides it and is quoted, while without one the score rests on how the patterns recur across the whole paper: eight families (stock vocabulary and phrases, signposts, semicolon and colon elaboration, "not X but Y" contrast, participial tails, low passive-voice share, uniform sentence length) measured as rates against human and model reference levels, discounted when they sit in only a few sections. Style alone stays at or below 85 and reaches high confidence only when most families agree across most sections. The result carries the per-family signals with their most repeated examples, and the vendors the authors name. AI use never lowers a score. At launch, a note under the panel says what cloud seats mean for this paper: consistent with a disclosed vendor, or the reviewer's call when there is none (local models stay the default). `consistency` flags a count stated with two values and an abstract number found nowhere else. The panel confirms both as leads and does not score prose style. Stored results from before these checks are rerun.

### Picking up development

Use `uv sync --locked`, then `uv run --locked scripts/check.py`. Build release artifacts with `uv run --locked scripts/build_package.py` and verify them with `uv run --locked scripts/check_install.py`. Start the app with `uv run --locked protoneo serve`; `protoneo data` identifies its data root. Existing user data is retained across package uninstall.

Older review runs can appear under **Runs** without a corresponding entry in **Review**. Do not reset the database to make that list match.

Remaining priorities: complete legacy removal, validate historical persistence upgrades, strengthen Review provenance and exports, harden Write workspace boundaries and rollback, and finish frontend lifecycle alignment. This release is a working checkpoint, not completion of that roadmap.
