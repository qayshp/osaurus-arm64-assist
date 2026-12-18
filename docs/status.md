# Project status and next work

**Checkpoint 2026-12-15.** This is an external Windows provider. The supported starting point for testing is Osaurus-managed Raptor 0.7 4B Q6_K on a Snapdragon X Plus Surface Laptop 7 with 16 GB and Hexagon v73. The [hardware checklist](hardware-checklist.md) covers prerequisites. Use [the source map](../CONTRIBUTING.md#find-the-relevant-code) to jump directly to a subsystem.

## Establish your starting point

Start from the current upstream `main` for new work. Preserve any existing work before switching branches. From a checkout, inspect the local state first.

```sh
git status --short --branch
git branch -vv
git remote -v
git log -1 --oneline
```

Check which remote is [upstream](https://github.com/qayshp/osaurus-arm64-assist). For a clone where it is `origin`, refresh the comparison without changing checked-out files.

```sh
git fetch origin --tags
git log --oneline --left-right HEAD...origin/main
git branch -r --no-merged origin/main
```

Check [open PRs](https://github.com/qayshp/osaurus-arm64-assist/pulls), [issues](https://github.com/qayshp/osaurus-arm64-assist/issues), [Actions](https://github.com/qayshp/osaurus-arm64-assist/actions/workflows/checks.yml) and [release assets](https://github.com/qayshp/osaurus-arm64-assist/releases) again. A fork, a local `main`, a published installer and an installed preview can all differ. Use [the installed preview status](releases.md#preview-updates-from-main) if available. Check the Store app version in Osaurus separately.

| Channel at review | What was verified |
|---|---|
| Public installer | [v0.1.9-alpha.1](https://github.com/qayshp/osaurus-arm64-assist/releases/tag/v0.1.9-alpha.1) at `4b6df7d`, Dec 15. ARM64 executable and checksum listed. Adds the installed version row above the update controls. |
| Upstream source | [Build 94](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/48958404537) at `f5f9149`, Dec 12. This snapshot reports package 0.1.7. It includes opt-in previews, Last reply, loaded model and memory rows, tray unload, busy feedback, optional queuing, expanded doctor, opt-in prompt reuse, limited JSON Schema and optional build signing after `v0.1.7-alpha.1`. |
| Reference laptop | [Preview 91](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/48518585909) at `1a86c62`, Osaurus 1.0.7.0. Dec 13 read-only inspection of installed metadata and files. All 26 Python sources matched build 94 after line-ending normalization. [Only documentation changed](https://github.com/qayshp/osaurus-arm64-assist/compare/1a86c62...f5f9149). This does not verify the running process or a new inference. |
| Release build | [Build 113](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/49495517257) at `4b6df7d`, Dec 15. Python 3.11/3.12 on Ubuntu and Windows, PowerShell 5.1 and 7, and the ARM64 installer passed. The installer and checksum are published. The updater selects 0.1.9 from 0.1.8. |

The other unmerged remote branch belongs to [closed PR #6](https://github.com/qayshp/osaurus-arm64-assist/pull/6). Its work was split into merged [#8](https://github.com/qayshp/osaurus-arm64-assist/pull/8) and [#11](https://github.com/qayshp/osaurus-arm64-assist/pull/11). Resume on `main`. [Provider naming #1](https://github.com/qayshp/osaurus-arm64-assist/issues/1) and [preview updates #4](https://github.com/qayshp/osaurus-arm64-assist/issues/4) are closed.

## How to interpret a request

Osaurus owns the chats, model files and settings. The watcher follows the Store app. The helper lists eligible Raptor profiles by default. **Advanced → Show experimental models** changes visibility while preserving saved IDs. Other models may simply delegate to Osaurus. [Routing and settings](model-sharing.md) · [Lifecycle](automatic-lifecycle.md)

For Raptor Hybrid, Auto uses 8K. An explicit 16K setting worked with little headroom. A worker keeps weights resident until unload. Reusing prompt tokens is a separate, experimental option that defaults off. The NPU processes the prompt and first token. A longer reply needs a successful state copy to the CPU. Check [which engine answered](support-and-troubleshooting.md#check-which-engine-answered) after each request. The selected profile, currently loaded model and last answer describe different things.

Ornith Q4 and Q2 use a different experimental split with CPU experts. Keep it separate from Raptor results. [Warm gains, cold costs and slower cases](benchmarks.md) explain why the helper offers explicit choices. [The original llama.cpp build](experiment-history.md) failed at DSP startup. The working path uses the pinned GenieX libraries on an already provisioned machine. It needs no separate GenieX server. Fresh-machine provisioning, wider hardware coverage, sustained reliability and energy savings remain unverified.

## Verification record

- **Physical inference, Nov 18, 2026.** [Receipt](../evidence/osaurus-1.0.4-revalidation.json) for helper `a6ea94d` (0.1.4) with Osaurus 1.0.4.0. Seven direct and seven Osaurus-routed checks passed at 8K. [Interpretation and routing procedure](osaurus-1.0.4-compatibility.md). Earlier [measurements and failure cases](../evidence/README.md) have their own versions and workloads.
- **Field observations, Dec 9, 2026, before the new queue controls.** On [preview 61](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/46993098126) (`210934e`) the reference machine recorded nine chat HTTP 429s in three bursts, each at roughly 0, 1 and 3 seconds. The logs cannot identify the caller or prove tool use caused the overlap. Separately, on [preview 62](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/48474091372) (`cef1e82`), `raptor-hybrid` reported `actual_mode=osaurus-native` and `osaurus_residency_policy`. Osaurus still held about 3,520 MiB while idle. The helper held no model. These are summarized observations from private diagnostics, with no public per-request trace.
- **Automated, Dec 12.** Build 94 passed Windows and Linux Python checks, Windows PowerShell 5.1 and 7 guards and ARM64 installer verification. CI uses fixtures for inference.
- **Automated, Dec 15.** Builds 105 and 113 passed Python 3.11 and 3.12 on Ubuntu and Windows, PowerShell 5.1 and 7 guards, and ARM64 installer verification. Both installers embed the nine-size egg icon. CI uses fixtures for inference.
- **Local source checks, Dec 13, `f5f9149`.** Windows ARM64, CPython 3.12.10, fresh virtual environment. Compilation passed. Of 398 tests, 396 passed, one skipped for directory symlink permissions and one failed in [test_compat.py](../tests/test_compat.py). The four isolated PowerShell checks passed in both shells. No installer or hardware inference ran in this review.
- **Portability retest, Dec 13, `f9d3101`.** On the same Windows ARM64 host, all 30 compatibility tests passed. The full suite passed 398 of 399 with the same directory symlink skip and no failures. Compilation and evidence validation passed. The collection tests now simulate native ARM64 and emulated x64 Python with fixed memory inputs. Production diagnostics are unchanged.
- **Local source checks, Dec 15, `9ca3df5`.** Linux x86_64, CPython 3.12. All 401 tests passed. Compilation, public-evidence validation and the nine-entry ICO structure passed. No Windows, PowerShell, installer or hardware run happened in this review.
- **Release verification, Dec 15, `9ca3df5`.** The public installer and checksum download without signing in. The SHA-256 matches `f2a3fd7d`. The executable is ARM64 PE `0xAA64`, reports version 0.1.8, and contains the nine icon sizes. `_select_release` selects `v0.1.8-alpha.1` from `0.1.7` and returns none for `0.1.8`. No Windows install or hardware inference ran.
- **Release verification, Dec 15, `4b6df7d`.** The public installer and checksum download without signing in. The SHA-256 matches `88fd3dcf`. The executable is ARM64 PE `0xAA64`, reports version 0.1.9, and contains the nine icon sizes. The tray menu shows `Version 0.1.9` from the package version. `check_for_update` and `_select_release` select `v0.1.9-alpha.1` from 0.1.8 and return none for 0.1.9. `download_update` verified the published installer. All 403 local tests passed. No Windows visual check, install or hardware inference ran.
- **Windows tray menu test, Dec 15, `e269d34`.** [Build 118](https://github.com/qayshp/osaurus-arm64-assist/actions/runs/49503584109) passed all seven jobs. On `windows-latest` with Python 3.11 and 3.12, `TrayWin32MenuTests.test_real_popup_menu_shows_disabled_version_row_above_update_controls` passed (`ok`). Each job log shows 404 tests and `OK`. The test calls the real Win32 popup menu functions. It checks that the disabled `Version 0.1.9` row is above the enabled **Check for updates** item. The visual check on Windows 11 ARM64 is still outstanding.

## Where to continue

The 0.1.9 release is published. The next work is the Snapdragon checks and a signed build. No open project issue specified a broader priority order at review. These are ways to contribute within the available environment.

**Without a device** — Run the [source checks](../CONTRIBUTING.md#source-checks). For compatibility changes, rerun `python -m unittest discover -s tests -p 'test_compat.py' -v`. Keep host-dependent inputs explicit. For a potential next task, investigate the 2K assumptions in the acceptance client below. A replay at 8K would need to verify fresh route metrics for each request and preserve the existing 2K checks.

**With an authorized Snapdragon tester** — Use [the hardware checklist](hardware-checklist.md) and a synthetic prompt. Record exact revisions, model hash and actual route. For an 8K retest, follow [the fresh metrics procedure](osaurus-1.0.4-compatibility.md#how-the-route-was-verified). The older [acceptance client](../tools/hardware_acceptance.py) still asserts 2K. For workload inspection alone, use [the offline dry run](long-context.md#reproduce-the-workload). Outstanding checks from #14 include the following.

- Observe the tray during load, a busy request and unload. Verify a competing request waits only within the configured limit or receives 429, and a busy unload preserves the worker. Check the current model clears after unload while Last reply remains historical.
- [Check prefix reuse](model-sharing.md#check-prompt-prefix-reuse-on-the-laptop) with the switch off and on. Compare answers and reused tokens on a shared prefix and changed input. Keep the default off pending correctness and memory evidence.
- Check a supported schema and an unsupported keyword against the [protocol tests](../tests/test_protocol.py). Confirm a parseable conforming reply on the native route and explicit rejection or documented delegation for the unsupported request.

**With release authority** — The 0.1.9 release is published. Recheck the Snapdragon checks and the tray icon and version row visual checks before the next release. Preserve chats, model IDs and unrelated providers through isolated upgrade and removal tests. A green source run alone leaves those checks outstanding. The updater stays project-owned: [why it uses GitHub Releases and when WinSparkle or Velopack would fit](updater-decision.md).

**Exploration only** — [Native Osaurus integration](native-integration-proposal.md) needs an upstream contribution path. [Discussion drafts](upstream.md) are unsent. [InferSSD](osaurus-1.0.4-compatibility.md#inferssd-015-follow-up) and [BigMoeOnEdge](https://github.com/Helldez/BigMoeOnEdge/issues/852) were separate SSD expert-streaming experiments. The latter's [earlier memory-limited runs](https://github.com/Helldez/BigMoeOnEdge/issues/697) explain why cache and starting RAM matter. Neither engine ships in this helper. Their workloads do not establish a speedup over Hybrid.
