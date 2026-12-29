# Archived experiments

Use [status](../docs/status.md) for the current candidate and [CONTRIBUTING](../CONTRIBUTING.md#source-checks) for supported checks. This directory holds historical test material outside the installer and test suite. Keep original measurements in [evidence](../evidence/README.md).

## Where the other prototypes went

The original lab used sibling directories for source checkouts, one-off drivers and private outputs. The following is a map of their reusable work. A new checkout needs none of those directories.

| Historical work | Where to resume |
|---|---|
| Raptor state transfer, Ornith expert placement and benchmark workers | [Engine](../src/osaurus_arm64_assist/engine.py), [native bindings](../src/osaurus_arm64_assist/native.py), [benchmark](../src/osaurus_arm64_assist/benchmark.py) and [timing boundaries](../docs/methodology.md). The old workers used fixed paths and particular native ABIs. |
| Context limits, repacking and installed long-history checks | [Context client](../tools/context_acceptance.py) and [workload procedure](../docs/long-context.md#reproduce-the-workload). The [installed check](../evidence/raptor-context-installed.json) used the 409-record conversation with seed 42 at 8K, both direct and routed. The [16K boundary](../evidence/raptor-context-16k-boundary.json) used a separate 16,128-token prompt. |
| Discovery, settings changes, Unicode streaming, expiry and routing | [Model-sharing receipts](../docs/companion-acceptance.md#automatic-model-and-settings-acceptance), [idle test](../docs/idle-policy.md#compatibility-boundary) and [route acceptance](../docs/osaurus-1.0.4-compatibility.md#repeat-the-route-check). The current verifier checks for overlapping admissions too. |
| llama.cpp, GenieX and InferSSD source trees | Separate upstream projects. The local `pr-29052` branch matched [the original PR head](../docs/experiment-history.md#the-original-objective) at review. The GenieX source checkout was v0.11.0 (`ae37518`). Use the [runtime lock](../runtime.lock.json) for deployed binary hashes and [versioned SSD trials](../docs/standalone-experiments.md) for the InferSSD revisions. |

Machine-specific setup, process cleanup and report-generation scripts were left out. So were private memory captures, chat and configuration exports, build directories, weights and third-party software. Use the [prerequisites and access guidance](../CONTRIBUTING.md#live-checks-and-distribution) to obtain required materials or request sanitized results from a tester.

## llama.cpp PR 29052 controls

Two original drivers from the [initial investigation](../docs/experiment-history.md) describe how to interpret [the Qwen microbenchmarks](../evidence/llama-pr-29052-qwen.csv) and [the HTTP checks](../evidence/llama-pr-29052-http.json).

- [Benchmark driver](llama-pr-29052/benchmark-final.py.txt) used separate prompt and generation tests, five repeats and JSON Lines output. The earlier pilot used three repeats. The pilot Adreno array lacked its closing bracket. The projection preserved its three complete objects by supplying just that delimiter. Keep the pilot separate.
- [HTTP driver](llama-pr-29052/chat-check.py.txt) records the three synthetic prompts, one server per backend and request timing boundaries. Its fixed server alias says nothing about the device. The arithmetic reply included extra words. The JSON answer was a string on CPU and a number on Adreno.

These are text snapshots for inspection only. Both assume a private directory layout and start real programs. The HTTP driver uses a fixed port and can capture arbitrary server output. Neither belongs in automated tests. See [the current checks](../CONTRIBUTING.md#source-checks).

## GenieX 0.11.0 controls

The [historical GenieX driver](geniex-0.11.0/benchmark-geniex.py.txt) explains the six [Qwen control results](../evidence/qwen-control.json). Each device used 128 or 512 prompt tokens followed by 128 generated tokens, five repeats and balanced power. These are combined workloads on a different engine from the separate PR tests above. The driver assumes a pre-provisioned local bundle and writes logs. Keep it as reference text. For current prerequisites see [hardware setup](../docs/hardware-checklist.md).

## Isolated tray updater, 0.1.6

These two original source files were recovered from ignored build output. They are deliberately stored as text. **Do not run them as a current upgrade test.** They rely on a historical checkout layout, release selection and cached runtime. The Python driver can download and run a real installer, write to disk and start and stop a server.

| Reference | What it tested |
|---|---|
| [Python driver](tray-update-0.1.6/isolated-tray-updater-acceptance.py.txt) | Seeded a synthetic installation by relabeling 0.1.6 source as 0.1.5. Simulated a tray selection, checked the 0.1.6 installer digest and Internet zone, then targeted an owned temporary root. |
| [C# CLI double](tray-update-0.1.6/OsaurusFixture.cs.txt) | Stood in for Osaurus. Restricted provider operations to a fixture loopback URL and paths under the fixture root. |

These sources document test design. No matching end-to-end result transcript was recovered. The fixture cannot establish a real older package upgrade, a human tray click, preserved chats in the Store app or successful inference.

For current behavior use the [tray](../tests/test_tray.py), [supervisor](../tests/test_supervisor.py) and [updater](../tests/test_updates.py) tests. For an authorized live check use [the release procedure](../docs/releases.md) and [#22](https://github.com/qayshp/osaurus-arm64-assist/issues/22). Verify the destination and that the Osaurus CLI resolves to a test double before exercising installation in isolation.
