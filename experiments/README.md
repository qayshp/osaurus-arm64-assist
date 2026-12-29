# Archived experiments

Use [status](../docs/status.md) for the current candidate and [CONTRIBUTING](../CONTRIBUTING.md#source-checks) for supported checks. This directory holds historical test material outside the installer and test suite. Keep original measurements in [evidence](../evidence/README.md).

## llama.cpp PR 29052 controls

Two original drivers from the [initial investigation](../docs/experiment-history.md) describe how to interpret [the Qwen microbenchmarks](../evidence/llama-pr-29052-qwen.csv) and [the HTTP checks](../evidence/llama-pr-29052-http.json).

- [Benchmark driver](llama-pr-29052/benchmark-final.py.txt) used separate prompt and generation tests, five repeats and JSON Lines output. The earlier pilot used three repeats. The pilot Adreno array lacked its closing bracket. The projection preserved its three complete objects by supplying just that delimiter. Keep the pilot separate.
- [HTTP driver](llama-pr-29052/chat-check.py.txt) records the three synthetic prompts, one server per backend and request timing boundaries. Its fixed server alias says nothing about the device. The arithmetic reply included extra words. The JSON answer was a string on CPU and a number on Adreno.

These are text snapshots for inspection only. Both assume a private directory layout and start real programs. The HTTP driver uses a fixed port and can capture arbitrary server output. Neither belongs in automated tests. See [the current checks](../CONTRIBUTING.md#source-checks).

## Isolated tray updater, 0.1.6

These two original source files were recovered from ignored build output. They are deliberately stored as text. **Do not run them as a current upgrade test.** They rely on a historical checkout layout, release selection and cached runtime. The Python driver can download and run a real installer, write to disk and start and stop a server.

| Reference | What it tested |
|---|---|
| [Python driver](tray-update-0.1.6/isolated-tray-updater-acceptance.py.txt) | Seeded a synthetic installation by relabeling 0.1.6 source as 0.1.5. Simulated a tray selection, checked the 0.1.6 installer digest and Internet zone, then targeted an owned temporary root. |
| [C# CLI double](tray-update-0.1.6/OsaurusFixture.cs.txt) | Stood in for Osaurus. Restricted provider operations to a fixture loopback URL and paths under the fixture root. |

These sources document test design. No matching end-to-end result transcript was recovered. The fixture cannot establish a real older package upgrade, a human tray click, preserved chats in the Store app or successful inference.

For current behavior use the [tray](../tests/test_tray.py), [supervisor](../tests/test_supervisor.py) and [updater](../tests/test_updates.py) tests. For an authorized live check use [the release procedure](../docs/releases.md) and [#22](https://github.com/qayshp/osaurus-arm64-assist/issues/22). Verify the destination and that the Osaurus CLI resolves to a test double before exercising installation in isolation.
