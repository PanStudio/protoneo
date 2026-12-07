# ProtoNeo

Structured deliberation with auditable evidence. ProtoNeo runs panels of language models over your documents on your own machine. Findings cite quotes that ProtoNeo checks against the source, and every run keeps a ledger of what each participant said.

One local process serves a web UI, an HTTP API and a CLI for these apps:

| App | What it does | CLI |
| --- | --- | --- |
| Review | Panel review of papers, theses, proposals, reports and assignments under reusable review programs, with verified citations, a reading room with Ask, and an author report exported as Markdown or PDF. | `protoneo review` |
| Write | Local manuscript revision driven by Review findings and author tasks. [PanCode](https://pancode.dev) edits a manuscript workspace you allow, one turn at a time, with PanWrite's section writer when that plugin is installed or PanCode's main agent otherwise. Each turn shows its diff and can be verified. Requires `pancode` on `PATH`. | |
| Decide | Weighs a decision record: assessors, one advocate per option and a judge decide which option the evidence favors. | `protoneo decide` |

The kernel also offers `protoneo run` for a run spec, `protoneo ai-text` for a style-pattern estimate of AI-written prose, and `protoneo cassette` to record and replay model responses offline. Models come from any OpenAI-compatible endpoint, such as a LiteLLM proxy, LM Studio or Ollama, configured through `LLM_BASE_URL` or `--provider-url`.

**uv is the only tool you need to install yourself.** It manages Python 3.12, project dependencies, isolated maintenance scripts, the frontend build runtime, release builds, and installed application environments. Use uv 0.9.2 or newer.

## Start from a checkout

```bash
uv python install 3.12
uv sync --locked
uv run --locked protoneo serve
```

A clean checkout builds its frontend automatically during the initial package installation. No separate Node installation is required. Open the local access URL printed by the server.

For development environment variables:

```bash
uv run --locked --env-file .env protoneo serve
```

The default bind address is `127.0.0.1:5002`. Configure a different address or port explicitly:

```bash
uv run --locked protoneo serve --host 127.0.0.1 --port 5002
uv run --locked protoneo serve --show-config
uv run --locked protoneo data
```

## Daily development

The project lock, `uv.lock`, covers Python dependencies. The default `dev` group includes the `test` and `lint` groups. Standalone maintenance scripts use PEP 723 inline metadata and their own committed `.py.lock` files, so build and frontend tasks do not first install the application's large runtime dependency set.

| Task | Command |
| --- | --- |
| Sync the full development environment | `uv sync --locked` |
| Sync runtime dependencies only | `uv sync --locked --no-dev` |
| Run all repository checks | `uv run --locked scripts/check.py` |
| Run Python checks only | `uv run --locked scripts/check.py --skip-ui` |
| Run backend tests | `uv run --locked pytest -q` |
| Lint Python | `uv run --locked ruff check protoneo apps tests scripts hatch_build.py` |
| Check Python types | `uv run --locked mypy` |
| Check architectural imports | `uv run --locked lint-imports` |
| Check module sizes | `uv run --locked scripts/check_sizes.py` |
| Install locked frontend dependencies | `uv run --locked scripts/ui.py install` |
| Start the frontend development server | `uv run --locked scripts/ui.py dev` |
| Build the frontend | `uv run --locked scripts/ui.py build` |
| Check frontend types, lint and tests | `uv run --locked scripts/ui.py check` |
| Run frontend tests once | `uv run --locked scripts/ui.py test -- --run` |
| Regenerate OpenAPI and TypeScript contracts | `uv run --locked scripts/gen_api.py` |
| Reject stale API contracts | `uv run --locked scripts/gen_api.py --check` |
| Install Playwright Chromium | `uv run --locked scripts/ui.py browsers -- chromium` |
| Run browser tests after building the frontend | `uv run --locked scripts/ui.py e2e` |

The frontend remains Vue/Vite. Its compiler and JavaScript dependency resolver run internally through the pinned `nodejs-wheel` package in the isolated `scripts/ui.py` environment. JavaScript dependencies remain locked by `ui/package-lock.json`; uv does not replace the JavaScript ecosystem. Every command above uses uv, and contributors do not need system Node or a separate JavaScript package-manager workflow.

Dependency changes are explicit:

```bash
uv add <runtime-package>
uv add --group test <test-package>
uv add --group lint <lint-package>
uv remove <runtime-package>
uv lock --upgrade-package litellm
uv sync --locked
```

Commit `pyproject.toml` and `uv.lock` together. Updating a standalone script's dependencies uses the same workflow:

```bash
uv add --script scripts/ui.py 'nodejs-wheel==24.19.0'
uv lock --script scripts/ui.py
```

Commit the script and its `.py.lock` together. `--locked` rejects stale locks; normal execution does not silently update dependency versions. For dependency inspection and cache maintenance:

```bash
uv tree
uv tree --outdated
uv python list --only-installed
uv cache dir
uv cache prune
```

## Build and verify a release

```bash
uv run --locked scripts/build_package.py
uv run --locked scripts/check_install.py
```

A release first sets `version` and `date-released` in `CITATION.cff`; the build refuses a version that differs from `pyproject.toml`.

The canonical build removes `ui/dist`, installs locked frontend dependencies, builds the UI, invokes `uv build`, and validates the wheel and sdist in `dist/`. Both artifacts contain static assets, built-in programs, prompts, app manifests and database migrations. Hatchling supplies the required frontend build hook; uv owns the build environment and packaging commands.

Release wheels and sdists carry the compiled frontend. Installed users do not download Node. A direct `uv build` from an uncompiled source checkout provisions the frontend through the same locked uv script.

The installation checker creates empty uv environments, installs both artifacts through uv's installer, checks dependency consistency, starts the application through `uv run` outside the repository with an empty runtime `PATH`, requests the UI and static assets, tests SIGTERM shutdown, and uninstalls. It also checks `uv tool install`. Before and after uninstall, it hashes the data-root files to verify preservation. No pip package is seeded into these environments.

Full runtime dependencies require substantial disk space. If `/tmp` is small, choose another temporary location:

```bash
uv run --locked scripts/check_install.py --temp-dir /path/with/enough/space
```

## Install as a uv tool

After building or obtaining a release wheel:

```bash
uv tool install --python 3.12 ./dist/protoneo-0.3.1-py3-none-any.whl
uv tool run --python 3.12 --from ./dist/protoneo-0.3.1-py3-none-any.whl protoneo serve
uv tool run --python 3.12 --from ./dist/protoneo-0.3.1-py3-none-any.whl protoneo data
uv tool list
```

Replace the filename with the release you obtained. The explicit `--from` keeps execution tied to your local wheel rather than resolving a package of the same name from a registry. To install a newly built replacement wheel, use `uv tool install --force --python 3.12 /path/to/new.whl`. For temporary execution without a persistent tool installation:

```bash
uv tool run --python 3.12 --from ./dist/protoneo-0.3.1-py3-none-any.whl protoneo serve
```

Remove the installed code with:

```bash
uv tool uninstall protoneo
```

Uninstalling removes the application environment and executable while preserving the data root and Write workspaces. Package publishing, when a release is ready and registry credentials are configured, uses `uv publish dist/*`; building and testing never publish automatically.

## Local state and configuration

New installations use the platform data location: `~/.local/share/protoneo` on Linux, `~/Library/Application Support/protoneo` on macOS, and `%LOCALAPPDATA%/protoneo` on Windows. Existing `~/.protoneo` roots remain in use for compatibility. Set `--data-root` or `PROTONEO_HOME` to choose another root. The `data` command prints the root and database path.

Server configuration precedence is CLI arguments, environment variables, a TOML config file, then defaults. The default config file is `$XDG_CONFIG_HOME/protoneo/config.toml` (normally `~/.config/protoneo/config.toml`) on Linux, the application support directory on macOS, and `%APPDATA%/protoneo/config.toml` on Windows. Select another file with `--config` or `PROTONEO_CONFIG`. Unknown keys and invalid ports are rejected before startup.

```toml
host = "127.0.0.1"
port = 5002
allow_remote = false
data_root = "~/Documents/protoneo-data"
apps = ["apps.review.manifest:manifest", "apps.write.manifest:manifest"]
# lineup = "my-lineup"
# provider_url = "http://127.0.0.1:1234/v1"
```

API keys belong in environment variables such as `LLM_API_KEY`, not the config file. A working-directory `.env` remains available for development; see [`.env.example`](.env.example). Binding beyond loopback requires `--allow-remote`. One server owns a data root at a time; the operating system releases its lock on exit. Use the `serve` subcommand for startup; the bare application command remains a deprecated alias.

Database migrations run transactionally. Unsupported schema versions are rejected; downgrades are unsupported. The tagged v0.2.0 release stored sessions as JSON, so its persistence compatibility also requires preserving those files.

## Citing

To cite ProtoNeo in your work, use GitHub's **Cite this repository** button on [the repository page](https://github.com/PanStudio/protoneo). It gives APA and BibTeX entries from the repository's `CITATION.cff`.

## License

[AGPL-3.0](LICENSE). Copyright 2026 Anthony Kougkas; see [NOTICE](NOTICE).

Part of PanStudio. Questions: contact@pancode.dev
