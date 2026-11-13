# Changelog

## v0.3.0 — 2026-09-26

- Review and Write share the redesigned local-first UI, with subscription login and improved LaTeX project preservation.
- All development, build, check, and installation commands use uv, including the pinned frontend toolchain.
- Clean builds produce wheels and source distributions with built-in apps, prompts, migrations, and static assets. Installation checks exercise both artifacts outside the checkout, plus uv tool installation and removal.
- Centralized server configuration and data paths, transactional migrations, data-root locking, and interrupted report handling improve local operation.
- Added the ProtoNeo SVG mark and matching favicon and touch icons.
- Intake compliance adds two integrity checks. `ai_writing` scores AI-written or AI-edited prose 0–100 with a confidence: an AI-use statement in the paper decides it and is quoted, while style evidence alone stays at or below 70 and never reaches high confidence. `consistency` flags a count stated with two values and an abstract number found nowhere else. The panel confirms both as leads and does not score prose style. Stored results from before these checks are rerun.

### Picking up development

Use `uv sync --locked`, then `uv run --locked scripts/check.py`. Build release artifacts with `uv run --locked scripts/build_package.py` and verify them with `uv run --locked scripts/check_install.py`. Start the app with `uv run --locked protoneo serve`; `protoneo data` identifies its data root. Existing user data is retained across package uninstall.

Older review runs can appear under **Runs** without a corresponding entry in **Review**. Do not reset the database to make that list match.

Remaining priorities: complete legacy removal, validate historical persistence upgrades, strengthen Review provenance and exports, harden Write workspace boundaries and rollback, and finish frontend lifecycle alignment. This release is a working checkpoint, not completion of that roadmap.
