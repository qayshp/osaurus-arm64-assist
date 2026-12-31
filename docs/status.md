# Project status and next work

**0.1.10 candidate** · [Roadmap](../ROADMAP.md) · [Milestone](https://github.com/qayshp/osaurus-arm64-assist/milestone/1)

This is an external Windows provider. The reference setup is Osaurus-managed Raptor 0.7 4B Q6_K on a Snapdragon X Plus Surface Laptop 7 with 16 GB and Hexagon v73. See the [hardware checklist](hardware-checklist.md) for prerequisites and the [source map](../CONTRIBUTING.md#find-the-relevant-code) for a subsystem.

## Establish your starting point

Start from the current upstream `main` for new work. Preserve any existing work before switching branches. From a checkout, inspect the local state first.

```sh
git status --short --branch
git branch -vv
git remote
git worktree list
git stash list
git log -1 --oneline
```

Check which remote is [upstream](https://github.com/qayshp/osaurus-arm64-assist). For a clone where it is `origin`, refresh the comparison without changing checked-out files.

```sh
git ls-remote --heads origin
git fetch origin --tags "+refs/heads/*:refs/remotes/origin/*"
git log --oneline --left-right HEAD...origin/main
git branch --no-merged origin/main
git branch -r --no-merged origin/main
```

Check [open PRs](https://github.com/qayshp/osaurus-arm64-assist/pulls), [issues](https://github.com/qayshp/osaurus-arm64-assist/issues), [Actions](https://github.com/qayshp/osaurus-arm64-assist/actions/workflows/checks.yml) and [release assets](https://github.com/qayshp/osaurus-arm64-assist/releases) again. A fork, a local `main`, a published installer and an installed preview can all differ. Use [the installed preview status](releases.md#preview-updates-from-main) if available. Check the Store app version in Osaurus separately.

| Channel at review | What was verified |
|---|---|
| Public installer | [v0.1.9-alpha.1](https://github.com/qayshp/osaurus-arm64-assist/releases/tag/v0.1.9-alpha.1) at `4b6df7d`, Dec 15. ARM64 executable and checksum listed. Adds the installed version row above the update controls. |
| Candidate source and CI | [PR #26](https://github.com/qayshp/osaurus-arm64-assist/pull/26) merged as `8559c2f` (0.1.10). [Build 124](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/51906854132) passed all seven jobs Dec 26 UTC, including ARM64 packaging. [Artifact verification](https://github.com/qayshp/osaurus-arm64-assist/issues/22#issuecomment-8086232290) and [candidate changes](../CHANGELOG.md#0110). Physical acceptance is pending. |
| Reference laptop before #27, Dec 31, 2026 host date | Store Osaurus 1.0.8.0 and installed helper 0.1.10, [preview 125](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/52644994068) at `fcdefa1`. The watcher was running and waiting for Osaurus. Check [#27](https://github.com/qayshp/osaurus-arm64-assist/issues/27) for the subsequent background pickup test. |
| Release build | [Build 113](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/49495517257) at `4b6df7d`, Dec 15. Python 3.11/3.12 on Ubuntu and Windows, PowerShell 5.1 and 7, and the ARM64 installer passed. The installer and checksum are published. The updater selects 0.1.9 from 0.1.8. |

At the Dec 29 review, upstream `main` contained the entire local and remote `maintenance/0.1.10` branch (`0d98401`). No PR was open. The [archive tag](https://github.com/qayshp/osaurus-arm64-assist/tree/archive/freebuff-prompt-cache-f716c81) retains two commits (`815b0c9`, `f716c81`) from [closed PR #6](https://github.com/qayshp/osaurus-arm64-assist/pull/6) outside the main ancestry. Use merged [#8](https://github.com/qayshp/osaurus-arm64-assist/pull/8) and [#11](https://github.com/qayshp/osaurus-arm64-assist/pull/11) for the implementation. Reapplying the archived patches would revisit superseded work.

### Installed preview and startup

The Dec 26 setup log recorded an upgrade from 0.1.9 to preview 124. On Dec 29, [automatic startup pickup of build 125](https://github.com/qayshp/osaurus-arm64-assist/issues/22#issuecomment-8248366719) took 32 seconds after a normal Start menu launch. The next scheduled poll succeeded. Both copies of all 26 Python files matched the new build after newline normalization. All 17 native files matched [GenieX 0.11.0](../runtime.lock.json). This does not verify chat preservation or live 0.1.10 handoff.

Automatic management and the per-user Startup shortcut were present. The [watcher](automatic-lifecycle.md) follows Osaurus and loads a worker on demand. Experimental profiles were visible. Model discovery and idle time used Osaurus defaults, with a 512 MiB memory floor, no queue wait and prompt caching off. Other machines can differ.

This installation follows [main previews](releases.md#preview-updates-from-main). The watcher checks at startup and about every two minutes while running. To test background discovery, record the running watcher's start time before a newer build succeeds, then observe [watcher status](automatic-lifecycle.md#status-and-troubleshooting) without selecting **Check for updates**. Verify that the same process stages the target and that setup restarts it on the expected commit. The three older 403s predate [timestamped diagnostics](releases.md#read-updater-diagnostics). Their cause remains unknown.

## How to interpret a request

Osaurus owns the chats, model files and settings. The watcher follows the Store app. The helper lists eligible Raptor profiles by default. **Advanced → Show experimental models** changes visibility while preserving saved IDs. Other models may simply delegate to Osaurus. [Routing and settings](model-sharing.md) · [Lifecycle](automatic-lifecycle.md)

For Raptor Hybrid, Auto uses 8K. An explicit 16K setting worked with little headroom. A worker keeps weights resident until unload. Reusing prompt tokens is a separate, experimental option that defaults off. The NPU processes the prompt and first token. A longer reply needs a successful state copy to the CPU. Check [which engine answered](support-and-troubleshooting.md#check-which-engine-answered) after each request. The selected profile, currently loaded model and last answer describe different things.

Ornith Q4 and Q2 use a different experimental split with CPU experts. Keep it separate from Raptor results. [Warm gains, cold costs and slower cases](benchmarks.md) explain why the helper offers explicit choices. [The original llama.cpp build](experiment-history.md) failed at DSP startup. The working path uses the pinned GenieX libraries on an already provisioned machine. It needs no separate GenieX server. Fresh-machine provisioning, wider hardware coverage, sustained reliability and energy savings remain unverified.

## Verification record

- **Updater diagnostics, Dec 31, 2026, `9aa41d7`.** Windows ARM64, CPython 3.12.10 in a fresh environment. Compilation and evidence validation passed. Of 431 tests, 430 passed and one directory symlink test skipped for permissions. Simulated API responses and watcher tests cover classification, redaction, timestamps and recovery. No live rate limit was induced.

- **Physical inference, Nov 18, 2026.** [Receipt](../evidence/osaurus-1.0.4-revalidation.json) for helper `a6ea94d` (0.1.4) with Osaurus 1.0.4.0. Seven direct and seven Osaurus-routed checks passed at 8K. [Interpretation and routing procedure](osaurus-1.0.4-compatibility.md). Earlier [measurements and failure cases](../evidence/README.md) have their own versions and workloads.
- **Field observations, Dec 9, 2026, before the new queue controls.** On [preview 61](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/46993098126) (`210934e`) the reference machine recorded nine chat HTTP 429s in three bursts, each at roughly 0, 1 and 3 seconds. The logs cannot identify the caller or prove tool use caused the overlap. Separately, on [preview 62](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/48474091372) (`cef1e82`), `raptor-hybrid` reported `actual_mode=osaurus-native` and `osaurus_residency_policy`. Osaurus still held about 3,520 MiB while idle. The helper held no model. These are summarized observations from private diagnostics, with no public per-request trace.
- **Historical baseline, Dec 12–13.** [Build 94](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/48958404537) at `f5f9149` (0.1.7) passed Windows and Linux Python checks, PowerShell 5.1 and 7 guards and ARM64 installer verification. All 26 installed Python sources on [preview 91](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/48518585909) at `1a86c62`, Osaurus 1.0.7.0, matched build 94 after line-ending normalization. [Only documentation changed](https://github.com/qayshp/osaurus-arm64-assist/compare/1a86c62...f5f9149).
- **Automated, Dec 15.** Builds 105 and 113 passed Python 3.11 and 3.12 on Ubuntu and Windows, PowerShell 5.1 and 7 guards, and ARM64 installer verification. Both installers embed the nine-size egg icon. CI uses fixtures for inference.
- **Local source checks, Dec 13, `f5f9149`.** Windows ARM64, CPython 3.12.10, fresh virtual environment. Compilation passed. Of 398 tests, 396 passed, one skipped for directory symlink permissions and one failed in [test_compat.py](../tests/test_compat.py). The four isolated PowerShell checks passed in both shells. No installer or hardware inference ran in this review.
- **Portability retest, Dec 13, `f9d3101`.** On the same Windows ARM64 host, all 30 compatibility tests passed. The full suite passed 398 of 399 with the same directory symlink skip and no failures. Compilation and evidence validation passed. The collection tests now simulate native ARM64 and emulated x64 Python with fixed memory inputs. Production diagnostics are unchanged.
- **Local source checks, Dec 15, `9ca3df5`.** Linux x86_64, CPython 3.12. All 401 tests passed. Compilation, public-evidence validation and the nine-entry ICO structure passed. No Windows, PowerShell, installer or hardware run happened in this review.
- **Release verification, Dec 15, `9ca3df5`.** The public installer and checksum download without signing in. The SHA-256 matches `f2a3fd7d`. The executable is ARM64 PE `0xAA64`, reports version 0.1.8, and contains the nine icon sizes. `_select_release` selects `v0.1.8-alpha.1` from `0.1.7` and returns none for `0.1.8`. No Windows install or hardware inference ran.
- **Release verification, Dec 15, `4b6df7d`.** The public installer and checksum download without signing in. The SHA-256 matches `88fd3dcf`. The executable is ARM64 PE `0xAA64`, reports version 0.1.9, and contains the nine icon sizes. The tray menu shows `Version 0.1.9` from the package version. `check_for_update` and `_select_release` select `v0.1.9-alpha.1` from 0.1.8 and return none for 0.1.9. `download_update` verified the published installer. All 403 local tests passed. No Windows visual check, install or hardware inference ran.
- **Windows tray menu test, Dec 15, `e269d34`.** [Build 118](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/49503584109) passed all seven jobs. On `windows-latest` with Python 3.11 and 3.12, `TrayWin32MenuTests.test_real_popup_menu_shows_disabled_version_row_above_update_controls` passed (`ok`). Each job log shows 404 tests and `OK`. The test calls the real Win32 popup menu functions. It checks that the disabled `Version 0.1.9` row is above the enabled **Check for updates** item. The visual check on Windows 11 ARM64 is still outstanding.

- **Candidate source checks, Dec 25, 2026, `d8a9e73`.** Windows ARM64, CPython 3.12.10. Of 418 tests, 417 passed and the directory symlink test skipped for permissions. Compilation, evidence validation (53 files and 127 timing rows), both PowerShell guard suites and simulated signing checks passed. The 14-case 8K replay uses historical answers and simulated admission counters. No live signing, install or device inference was performed.
- **Handoff review, Dec 29 host date, evidence through `ef0d667`.** Same implementation as `8559c2f`. On Windows ARM64, Python 3.12.10 in a fresh environment compiled successfully. Of 418 tests, 417 passed and one directory symlink test skipped for permissions. The eight offline acceptance tests passed separately. The 4K context dry run generated workloads and executed zero requests. Validation covered 58 manifest files and 127 timing rows. An independent reader checked navigation, manifest coverage and [standalone results](../evidence/README.md#standalone-windows-records). The review clarified tray availability and routed authentication. PowerShell guard suites, setup, signing and live inference were not rerun.

## Where to continue

The [0.1.10 hardware check](https://github.com/qayshp/osaurus-arm64-assist/issues/22) tracks the next release decision. Use the [roadmap](../ROADMAP.md) for later work.

**Without a device** — Run the [source checks](../CONTRIBUTING.md#source-checks). To replay the acceptance fixtures alone, run `python -m unittest discover -s tests -p 'test_hardware_acceptance.py' -v`. Keep host-dependent inputs explicit.

**With an authorized Snapdragon tester** — Use the [hardware checklist](hardware-checklist.md) and synthetic inputs. Record exact revisions, model hash and actual route. Follow the [8K and legacy 2K procedure](osaurus-1.0.4-compatibility.md#repeat-the-route-check). Use the separate [long-context workload](long-context.md#reproduce-the-workload) for capacity testing. Use [#22](https://github.com/qayshp/osaurus-arm64-assist/issues/22) for candidate checks and [#23](https://github.com/qayshp/osaurus-arm64-assist/issues/23) for later cache and queue measurements.

- Observe the tray during load, a busy request and unload. Verify a competing request waits only within the configured limit or receives 429, and a busy unload preserves the worker. Check the current model clears after unload while Last reply remains historical.
- [Check prefix reuse](model-sharing.md#check-prompt-prefix-reuse-on-the-laptop) with the switch off and on. Compare answers and reused tokens on a shared prefix and changed input. Keep the default off pending correctness and memory evidence.
- Check a supported schema and an unsupported keyword against the [protocol tests](../tests/test_protocol.py). Confirm a parseable conforming reply on the native route and explicit rejection or documented delegation for the unsupported request.

**With release authority** — Check the tray artwork, version and build on the candidate. Preserve chats, model IDs and unrelated providers through isolated upgrade and removal tests. Real signing still needs an authorized certificate holder. Follow the [release procedure](releases.md#build-a-draft-release) and [updater decision](updater-decision.md).

**Exploration only** — [Native Osaurus integration](native-integration-proposal.md) needs an upstream contribution path. [Discussion drafts](upstream.md) are unsent. The [standalone engine trials](standalone-experiments.md) and [archived test sources](../experiments/README.md) preserve past approaches without adding a runtime dependency.
