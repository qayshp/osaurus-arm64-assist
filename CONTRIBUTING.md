# Contributing

Start with [status and next work](docs/status.md) for the current branch, verification gaps and release differences. [AGENTS.md](AGENTS.md) is a short guide to the same project constraints. Work in a Git checkout. The installed app folder is replaced on upgrade and omits tests, evidence and development files. The [public repository](https://github.com/qayshp/osaurus-arm64-assist) contains the complete set.

This project is an experimental community companion, not an official Osaurus, Qualcomm or llama.cpp release. Changes here do not grant approval to submit elsewhere. Follow each upstream project's current instructions and maintainers' preferred contribution route; do not automatically open upstream PRs or post comments on someone else's behalf.

## Find the relevant code

Start in [src/osaurus_arm64_assist](src/osaurus_arm64_assist/) and the matching files in [tests](tests/). Read just the row for the task.

| Question | Start here | Reference |
|---|---|---|
| Which models appear and how are IDs preserved? | `osaurus_sync.py`, `model_settings.py`, `catalog.py`, [connection script](scripts/Connect-Osaurus.ps1) | [Sharing](docs/model-sharing.md) and [provider migration](docs/provider-label.md) |
| Which engine answered, or why did it return 429? | `server.py` → `lifecycle.py`, `residency.py` → worker or `osaurus_proxy.py` | [Route checks](docs/support-and-troubleshooting.md#check-which-engine-answered) |
| How are tokens, tools and handoff handled? | `protocol.py`, `worker.py`, `engine.py`, `native.py` | [Context limits](docs/long-context.md) and [measurement definitions](docs/methodology.md) |
| Who owns a running process? | `supervisor.py`, `tray.py`, `windows_process.py`, `idle_policy.py`, [scripts](scripts/) | [Lifecycle](docs/automatic-lifecycle.md) and [idle policy](docs/idle-policy.md) |
| What gets built or installed? | `compat.py`, `cli.py`, `updates.py`, `preview.py`, [packaging](packaging/), [workflows](.github/workflows/) | [Hardware checklist](docs/hardware-checklist.md) and [release procedure](docs/releases.md) |
| Has this experiment already been tried? | [Research and retired drivers](experiments/README.md), [original investigation](docs/experiment-history.md), [standalone engines](docs/standalone-experiments.md) | [Evidence index](evidence/README.md) |

## Before changing behavior

Read [support limits](docs/support-and-troubleshooting.md), [benchmark methodology](docs/methodology.md) and the implementation. Explain the concrete trigger and expected behavior. Keep native ABI/runtime changes separate from unrelated server or UI changes so failures remain diagnosable.

For a runtime or model profile change, record the source and hashes, architecture/quantization, context/cache settings and signed-DSP prerequisites. Do not mix arbitrary native libraries. A fake backend or CI pass is useful for protocol tests but is not evidence of physical NPU execution.

Keep clients on loopback, preserve authentication and keep provider and model IDs stable for existing chats. Never unload Osaurus's models behind its back. The helper serializes inference across both routes and guards its own worker. Keep settings, ownership checks and observable fallback reasons intact.

## Source checks

Use CPython 3.11 or 3.12 with pip and venv from the checkout root. No Osaurus account, model, native runtime, GitHub CLI or NPU is needed. Use a fresh environment. If `.venv` already exists, choose a new path. On Windows PowerShell use

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On Linux use

```sh
python3 -m venv .venv
. .venv/bin/activate
```

If activation is unavailable, substitute the environment's Python executable for `python` below. Use the same commands on either platform. The first two steps need access to the locked wheels or a populated local cache.

```sh
python -I -m pip install --disable-pip-version-check --require-hashes --only-binary=:all: -r requirements.lock
python -I -m pip install --disable-pip-version-check --no-build-isolation --no-deps -e .
python -m compileall -q src tests
python -m unittest discover -s tests -v
python evidence/check_public_evidence.py
git diff --check
```

For a focused check, use `python -m unittest discover -s tests -p 'test_residency.py' -v` and substitute the relevant filename. Compare failures and skips with [known results](docs/status.md#verification-record). The tests use temporary files and local HTTP fixtures. A hosted Windows run can miss a native ARM64 failure.

For Windows script changes run these isolated checks in both Windows PowerShell 5.1 and PowerShell 7 with Python on PATH. See [CI](.github/workflows/checks.yml) for syntax checks and the exact matrix.

```powershell
.\scripts\Test-SafetyGuards.ps1
.\scripts\Test-AutoStartGuards.ps1
.\scripts\Test-ProviderNaming.ps1
.\scripts\Test-LoopbackHttp.ps1
```

## Live checks and distribution

Get the device owner's agreement before changing an installation, running inference on their machine or touching real app data. Use [the prerequisites](README.md#prerequisites) and [third-party sources](THIRD_PARTY_NOTICES.md). Obtain weights through Osaurus or the licensed publisher and the matched runtime through [the lock](runtime.lock.json). Ask an authorized hardware tester for a sanitized receipt if a device, approved DSP package or private trace is unavailable. A signing key stays with the authorized signer.

Use the [installed controls](docs/automatic-lifecycle.md) for lifecycle checks. Validate removal and reinstallation in an owned temporary root before claiming cleanup is safe. Do not delete models, alter unrelated providers, change machine startup or stop unknown services to make a test pass.

Keep release, preview and live testing separate. A successful push to `main` can update opted-in installations automatically, even for a documentation change. Coordinate a merge or release with maintainers. Follow [the release procedure](docs/releases.md) only when authorized.

Real acceleration reports must include [the benchmark fields](.github/ISSUE_TEMPLATE/benchmark.yml), exact token counts, complete response time and all relevant worse/failure cases. Show startup and peak memory alongside warmed speed. A correct extraction does not establish broad quality or battery efficiency.

## Publishing evidence

Use only synthetic or explicitly shareable prompts. Remove local paths, account identifiers, keys, app configuration, process command lines and private documents. Do not commit native runtime binaries, model weights, downloaded archives, virtual environments or large traces. Record upstream release links and checksums instead.

The checked-in historical evidence is a curated snapshot. If correcting it, identify the source field and preserve the original measurement context. Do not silently rewrite an old benchmark as though it tested a new companion release.

When adding a receipt, index it in [evidence/README.md](evidence/README.md). Update [the manifest](evidence/manifest.json) only for reviewed files, including the index itself. Record byte length and SHA-256 of the exact bytes, preserving line endings. The validator checks listed hashes, selected privacy patterns and the original timing rows. Compare `git ls-files evidence` with the manifest separately to catch omissions. Never regenerate hashes just to silence a failure.

## Documentation review

Include changes to behavior, rationale, reproduction steps and verification limits in the same PR as the work. Update the relevant guide in place. Keep [status](docs/status.md) short and link significant changes to dated results, source commits and any remaining decision or next check. Track active work on GitHub. Keep proposals and historical results labeled.

Use this short review at a handoff or milestone. Routine changes need only the affected steps.

1. [Refresh the comparison](docs/status.md#establish-your-starting-point). Check worktrees, stashes, ignored source under build outputs and known experiment directories as well as branches, tags, issues and PRs. Preserve existing edits and historical refs. Record the reusable result or procedure. Leave private inputs, vendor checkouts, caches and executables outside Git.
2. Separate checkout, passing workflow, published assets and actual installation. Record the installed manifest, app and runtime versions, relevant overrides, active process evidence, startup and update triggers, last success and outstanding failures. If access is missing, link the authorized verification steps. A file on disk cannot establish which engine ran.
3. Review intended public attribution, author and committer email, staged files, CI output, installer contents, uploaded diagnostics and external service requests. The watcher checks GitHub for updates. Treat local logs as private. Report suspected exposure privately without copying the value. Obtain approval before changing access or rewriting history.
4. Follow the README in a fresh context. Check links, paths and arguments, run the [source checks](#source-checks) and record what ran, what was inspected and what still needs hardware. Have an independent reader identify the next task, its success criteria and approval boundaries using the repository alone. Fix gaps before handoff.

## Native Osaurus support

See [upstream research](docs/upstream.md) and the [discussion outline](docs/native-integration-proposal.md). Windows-native app changes need a maintainer-supported code/contribution path. This repository can independently improve the loopback companion and public documentation.
