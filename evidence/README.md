# Benchmark and companion acceptance evidence

These sanitized records cover one Windows ARM64 Surface Laptop 7. The original benchmarks and early companion checks ran on November 14–15, 2026. The later compatibility checks below used different versions and workloads. Keep each phase separate when interpreting the results.

For measurements from other builds and engines see [standalone Windows records](#standalone-windows-records).

- On November 18, companion 0.1.4 passed seven Raptor checks directly and the same seven through [Osaurus for Windows 1.0.4.0](osaurus-1.0.4-revalidation.json) at Auto 8K. The same record includes separate InferSSD build 266 checks, including a failed Ornith Q4 load.
- On November 19, [InferSSD 0.1.5 build 294](inferssd-0.1.5-windows-arm64.json) answered two Ornith Q4 prompts using CPU and SSD reads after a memory-reserve stop on the first attempt. The small-model Vulkan control still produced garbled text. [Version details and limits](../docs/osaurus-1.0.4-compatibility.md)

Version 0.1.4 adds [4K](raptor-context-4k.json), [8K with repack/CPU control](raptor-context-8k-repack.json), [8K without repack](raptor-context-8k.json), [16K](raptor-context-16k.json), and [near-boundary 16K capacity](raptor-context-16k-boundary.json) receipts. [Context provenance](raptor-context-provenance.json) and [interpretation](../docs/long-context.md) retain the memory-floor failure, load settings, stage timings and short-output scope. [Provider migration](provider-label-live.json) records preservation of the existing provider identity when renaming it NPU Hybrid. These are separate from the old 2K comparison tables.

The 0.1.3 [model-sharing provenance](companion-model-sharing-provenance.json), [live inference](companion-model-sharing-live.json), [follow-up checks](companion-model-sharing-followup.json), and [source-settings checks](companion-model-sharing-settings.json) form a separate functional verification phase. They preserve two failed short-budget Qwen answer checks as well as successful NPU handoff, streaming, automatic discovery and settings propagation. They are not new CPU/GPU/NPU speed comparisons. See [the interpretation](../docs/companion-acceptance.md#automatic-model-and-settings-acceptance).

The original benchmarks include slower cases and unsuccessful loads. They do not establish that the current companion build passed a clean-machine install or that another device or model is supported.

The `companion-*` files are a separate set of installed-companion acceptance observations on the same machine. Read [their exact scope and retained failures](../docs/companion-acceptance.md). They must not be mixed into the historical benchmark medians or counted as clean-machine DSP provisioning proof.

`shared-idle-live.json` separately records 0.1.1 idle-policy verification: the unchanged live Osaurus setting was 300 seconds, and an isolated CPU worker unloaded after about 301.14 seconds despite 299 health polls. See [idle-policy behavior and limits](../docs/idle-policy.md). This is a cleanup observation, not a throughput or model-quality score.

[automatic-lifecycle-live.json](automatic-lifecycle-live.json) separately records 0.1.2 lifecycle verification: normal Osaurus CLI quit stopped the managed server and a loaded CPU worker, the waiting watcher had a measured memory cost, the registered companion Startup shortcut was activated, and Osaurus CLI launch restored the server with seven automatically discovered profiles. It also records Disable/Enable, repeated-enable identity and preservation checks. These checks ran in the existing signed-in session; they do not establish reboot or fresh-sign-in behavior. See [automatic lifecycle and measurement boundaries](../docs/automatic-lifecycle.md#live-verification-on-the-test-laptop).

The original raw results remain private/local. This public projection preserves selected numeric summaries, request timings, synthetic input/output text, token counts and model fingerprints. It omits local absolute paths, configuration exports, credentials, host identifiers, exact wall-clock timestamps, process inventories, private conversation, model weights and vendor binaries. Original artifact basenames in CSV/provenance fields are historical identifiers, not paths to a hidden public archive.

| File | Purpose |
|---|---|
| `environment.json` | Hardware/software observation and important controls/limitations |
| `model-identities.json` | Exact GGUF filenames, sizes and SHA-256 fingerprints |
| `workloads.json`, `project-harbor.txt` | Full synthetic document and exact tasks |
| `stage-timings.csv` | 127 recorded request/control/warm-up rows; blanks mean unrecorded stages |
| `load-observations.json` | Available single-start construction/control observations |
| `raptor-state-handoff.json`, `raptor-*-requests.json` | New CPU, NPU and NPU-prefill/CPU-decode experiment |
| `ornith-q4-assist.json`, `ornith-q4-*-requests.json` | New unchanged-Q4 CPU-expert/NPU experiment |
| `ornith-q2-comparison.json` | CPU, Adreno-assisted, NPU-assisted and failed full-NPU probes |
| `raptor-earlier-fixed.json`, `raptor-earlier-http.json` | Earlier CPU/OpenCL/NPU balanced/burst data and cache behavior |
| `ornith-q4-earlier-opencl.json` | Earlier CPU/OpenCL hybrid, failed full-device probes and cache behavior |
| `qwen-control.json` | Earlier tiny-model CPU/OpenCL/NPU bring-up controls |
| `companion-acceptance-provenance.json` | Hardware/native target, profile intent and receipt provenance for the separate companion validation phase |
| `companion-raptor-hybrid.json` | Seven direct synthetic companion cases, including tools, history, Unicode SSE, long extraction and JSON |
| `companion-raptor-osaurus.json` | Final fourteen-case suite after reinstall: seven direct cases and all seven through Osaurus, plus exact 32/8 benchmark smoke; supersedes the omitted initial ten-case route receipt |
| `companion-ornith-q4-assist.json`, `companion-ornith-q4-gpu-assist.json` | Two-case arithmetic/Unicode smokes using original Q4 weights with CPU experts + NPU or Adreno |
| `companion-qwen-cpu.json` | Two strict expected-output failures retained despite valid CPU API transport |
| `companion-server-crash.json` | Single owned server-crash/worker-exit observation |
| `companion-clean-removal.json`, `companion-clean-reinstall.json` | Actual owned-installation/provider lifecycle, seven restored profiles, key rotation and preservation of unrelated providers/agents/configuration |
| `companion-preserved-models.json` | Fresh complete SHA-256 checks of original Q4 Ornith and Q6_K Raptor after the lifecycle exercise |
| `companion-fixed-raptor-cpu.json`, `companion-fixed-raptor-npu.json`, `companion-fixed-raptor-gpu.json`, `companion-fixed-raptor-hybrid.json` | Packaged 0.1.0 comparison with 512 input and 128 generated tokens, one complete warm-up and three measured runs per mode, including exact input/generated IDs and per-run stages |
| `companion-fixed-raptor-validation.json` | Independent identical-input/exact-count/actual-mode/median checks, expected GGUF hash, implementation revision, summary ranges and comparability limits |
| `companion-final-state.json` | Final healthy/connected loopback state after explicit model unload: seven profiles, no native workers, unchanged unrelated configuration and no startup task |
| `automatic-lifecycle-live.json` | Separate 0.1.2 live lifecycle, registered-shortcut activation, seven-profile discovery, memory, Disable/Enable and preservation observations |
| [`raptor-context-installed.json`](raptor-context-installed.json) | Installed 0.1.4 automatic 8K profile, direct and routed history checks, handoff and unload |
| [`osaurus-1.0.4-revalidation.json`](osaurus-1.0.4-revalidation.json) | November 18 compatibility and route checks, plus separate installed InferSSD controls |
| [`inferssd-0.1.5-windows-arm64.json`](inferssd-0.1.5-windows-arm64.json) | November 19 isolated x64 InferSSD follow-up on Windows ARM64 |
| `manifest.json` | SHA-256 and size of the curated data files at publication |

All favorable and unfavorable modes were retained in the summaries. Failed/memory-guarded/timed-out probes do not supply valid inference throughput. An interrupted child with no exception string can still be an incomplete timeout; inspect its completion and parent-monitor fields.

For interpretation, read [benchmarks](../docs/benchmarks.md) and [methodology](../docs/methodology.md). Do not combine the older cached summaries with the newer fresh-context summaries or attribute Q4/Q2 ratios solely to quantization. Different wrappers, loading policies, sampling/default behavior and token-count conventions are recorded as limits.

New community measurements should include their own model/runtime hashes, hardware, settings, every tested mode, loading/first-use time, warm-up/repeat counts, token counts, complete response times, memory and failures. Do not upload real user prompts, local app configurations or unsanitized logs. CI can check structure and integrity; it cannot execute this NPU on an ordinary hosted x64 runner.

## Standalone Windows records

These are field selections from existing local summaries and logs, separate from the 127 companion research timing rows. File dates are host-local modification dates. Missing fields are unknown. See [historical drivers and recovery notes](../experiments/README.md) and [engine comparisons, prompts and original reports](../docs/standalone-experiments.md).

| Projection | Interpretation |
|---|---|
| [PR 29052 controls](llama-pr-29052-qwen.csv) | llama.cpp build 11036, `38abb0d8b`, Qwen3-0.6B Q4_0. Each row describes prompt processing or generation separately. `ts` is tokens/s, `ns` elapsed nanoseconds. Three repeats for pilot, five for final and clean-session. The CPU runs used no device offload. |
| [PR HTTP probes](llama-pr-29052-http.json) | Same build family, pre/post-update checks. Startup through health, arithmetic HTTP duration, client stream timings for a different prompt and engine timings for non-streamed requests. No successful HTP request on this build. |
| [InferSSD under Prism](inferssd-0.1.4-windows-prism.json) | 0.1.4 launcher failure and CPU/Vulkan controls. Zero-based prompt indexes. The first CPU invoice reused three tokens. Compare with the [0.1.5 follow-up](inferssd-0.1.5-windows-arm64.json). |
| [BigMoeOnEdge attempts](bigmoeonedge-windows-arm64.csv) | One row per process receipt from 0.46.1 through 0.53.0. Versions come from the test series, checked against CSV engine headers where present. IDs are local to this table. |
| [Standalone checks](standalone-checks.json) | GenieX, BigMoeOnEdge HTTP and an isolated Windows registration check. These are separate from helper acceptance. |

For BigMoeOnEdge, `auto` and `options` record the planner switch when known and the additional trial settings. The empty string after `--prefill-device` was intentional. `header_*` fields are startup settings, while `cache_budget_MiB` is the engine's summary budget after fitting. `wall_s` and `first_visible_s` start at process launch. `load_s`, `prefill_s`, device tokens and decode speed come from the token CSV summary. Do not add these overlapping clocks. A negative cache hit rate means unavailable. Memory lows and peaks are sampled in MiB.

`token_rows` counts numeric rows, including partial output with no summary. Zero means an empty token trace, blank means no trace. A guard stop is an external interruption. Compare only matched completed runs, keeping historical guard-off and Defender-off diagnostics separate. Never disable protection to reproduce these records.
