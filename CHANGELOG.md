# Changelog

## v0.3.1 — 2026-12-02

Review quality, an acting audit and reliable finalization. The repository moved to [PanStudio/protoneo](https://github.com/PanStudio/protoneo).

- Review panels assess the submitted work on its merits. The weakness quota, the default rejection case and target acceptance rates are gone, and only a listed weakness can cap merit. The gate tests the decisive concern and the decisive strength alike.
- Every audit finding gets a disposition, and grounded findings are repaired once. Send-backs keep the reviewer's judgment, and sign-off shows open audit findings. A tick changed after signing asks for a new signature.
- Writers produce plain technical prose that follows the synthesis, keep number scope, leave disputes open and keep unverified claims out of the record.
- Quote verification is stricter. A quote that reverses a claim, drops or adds a minus sign, or changes a decimal range no longer verifies, and a quote cited at the wrong span verifies where the document holds it. The number check reads superscripts, thin-space thousands and merged ranges.
- The judge reads unlabeled ratings on the form's scale, reads figures by caption and text, and never lets a figure description settle a finding. The panel's median and spread sit on the field's scale values.
- The AI-text estimate is worded as a style-pattern signal, not a verdict, and declared AI assistance is reported apart from it.
- Lineups can be edited, saved and switched in Settings and through the API. Each review job is pinned to the lineup it launched with. Local nodes are gated to their resident models, and a step's turns are grouped by model so each model loads once.
- A failed model seat is retried once before the independent quorum is judged, and a cut-off reply is named instead of being mined for a nested object.
- The `copilot/` subscription route is removed.
- The legacy Paper Review app no longer ships its offline packet review.
- Venue forms are taken from the worksheet only. Numbered options are oriented and text questions classified on import, and stale exports are marked.
- Startup and reads are faster: cold `/models` 1.35 s to 10 ms, cold `/readiness` 1.2 s to 13 ms, and `GET /api/v1/batch` carries reads made in the same moment as one request.
- Write runs each turn through PanCode (`pancode run --output-format stream-json`). PanWrite's section writer is the default writer when installed. A turn can instead use PanCode's main agent, confined to local read and edit tools, or another PanCode agent whose tools stay on the machine (no shell, no web); the session page and `GET /api/v1/apps/write/writers` list them. Every turn pins the route preflight judged, records its writer, and keeps a cancelled main-agent session resumable. On Linux, a server restart stops a PanCode turn it left running.
- Review, Write and Decide pages say why a run stopped, can start a stopped run again, and keep verdicts and choices on the server.
- The full-project mypy gate is green, and CI runs SHA-pinned actions.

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
