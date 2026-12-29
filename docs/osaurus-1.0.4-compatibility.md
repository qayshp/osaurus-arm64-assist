# Osaurus for Windows 1.0.4 compatibility

On **November 18, 2026**, companion **0.1.4** passed **14/14 synthetic Raptor checks** with the installed **Osaurus for Windows 1.0.4.0**: seven directly against the companion and seven through Osaurus. All seven routed requests were attributed to the automatically shared Raptor hybrid profile at **8192 context**, with a state transfer and no stock-engine fallback. The [machine-readable revalidation receipt](../evidence/osaurus-1.0.4-revalidation.json) records the cases, outputs and execution evidence.

This is a compatibility recheck on the same Snapdragon X Plus / Hexagon v73 / 16 GB Surface laptop. It does not replace the original benchmark evidence, certify every model or agent, or establish that every newer Osaurus version is compatible. The companion remains an external community provider with its separately pinned GenieX native runtime.

## What Windows 1.0.4 changes

The installed application's 1.0.4 release-notes resource and the [official Windows release announcement](https://community.osaurus.ai/t/osaurus-1-0-4-for-windows-is-out/73), published November 17, describe GitHub skill update review with local-edit preservation and undo, plus support for external agent programs speaking **Pi's RPC protocol**. Fixes cover speech-model installation, workflow setup, command-capable agent selection, available-tool reporting, network discovery and invite-dialog handling.

Pi RPC supplies an **agent runtime** that runs agent conversations through Osaurus's models. The companion supplies an **OpenAI-compatible model inference provider** that executes supported GGUF work through CPU, Adreno or Hexagon profiles. These operate at different layers: the new agent option does not itself select an NPU backend, supply a signed HTP payload or implement the companion's NPU-prefill/CPU-continuation handoff. The existing OpenAI-compatible provider path remains usable in this tested Windows build.

Windows and macOS release numbers must be checked separately. The public macOS application's [changelog](https://osaurus.ai/changelog) is not evidence of the Windows Store build's features. Likewise, the [Windows documentation baseline](https://raw.githubusercontent.com/osaurus-ai/osaurus-docs/master/windows-baseline.json) still identifies an earlier documented build; the installed package, its embedded notes and the Windows-specific announcement identify the version tested here.

## What passed

Both request paths used the automatically discovered **Raptor 0.7 4B Q6_K** profile, architecture `spark2_5`, with settings inherited from Osaurus. Auto selected an 8192-token context and the larger-context memory policy documented in [Raptor context support](long-context.md). The weights and quantization were retained.

| Synthetic check | Direct companion | Through Osaurus 1.0.4 |
|---|---|---|
| Arithmetic | Pass | Pass |
| Unicode SSE streaming | Pass | Pass |
| Conversation history | Pass | Pass |
| Project Harbor fact extraction | Pass | Pass |
| Forced tool call | Pass | Pass |
| Tool-result round trip | Pass | Pass |
| JSON-object output | Pass | Pass |

These are bounded API checks with synthetic input. The receipt retains the actual requests, token usage and answers. They do not exercise the complete Osaurus UI agent harness, every tool policy, every template or arbitrary real-world documents. They also do not replace the separate [long-context extraction and capacity tests](long-context.md).

The health snapshot during the checks read model sharing and idle policy as **live**. Four automatic chat profiles were available, two non-chat assets were excluded, and the source idle preference resolved to 300 seconds. Timer expiry itself was not waited out. Native weights were explicitly unloaded after the checks; the subsequent health snapshot reported no loaded model or attached native worker. Starting the updated app automatically started the companion; quitting Osaurus then stopped the companion server and returned the watcher to `waiting`, with no automatic error. These are single startup/quit observations, rather than a full lifecycle/sleep/resume campaign.

The largest input in this suite was 983 tokens. The configured 8192-token context was verified, but this recheck did not repeat the near-8K or 16K capacity tests.

## How the route was verified

Direct companion responses contain an `assist` extension reporting the requested and actual modes, configured context and stage metrics. Osaurus normalizes that private extension out of the responses it returns. Its absence after routing therefore does not demonstrate a fallback or a failed handoff.

For each routed request, the test recorded companion `/metrics` before and after the request, ran requests serially, and required a **fresh** record for the selected automatic profile. Each of the seven records reported `actual_mode: hybrid`, `context_length: 8192`, no fallback reason and positive `state_bytes`. This attributes the requests to the intended native handoff path. The recheck did **not** independently sample physical NPU utilization counters, power or energy; those conclusions must not be inferred from the route metadata.

Programmatic requests through Osaurus must also use its provider-qualified routing ID. The companion's own API accepts the raw profile ID; Osaurus accepts `<provider-id>/<companion-model-id>`. Obtain the provider ID from the selected model's `owned_by` field or the provider registration, and preserve the complete inner profile ID, including its `osaurus/` prefix. The display name **NPU Hybrid** is not the provider ID.

The initial test used an unqualified ID and received `model_not_found`. Earlier successful Windows tests had already used the provider prefix; correcting the test identifier restored routing. This was a test-harness mistake, not evidence of an application regression. A later answer-only run was extended with the fresh-metrics checks above before being counted as execution acceptance.

## Repeat the route check

The [acceptance client](../tools/hardware_acceptance.py) now supports an 8K replay. It adds an admission counter check that the historical test did not have. To test the verifier offline, run `python -m unittest discover -s tests -p 'test_hardware_acceptance.py' -v` from the checkout. This replays public answers and metrics with simulated server state.

**Check access first.** The client authenticates to the helper using its configuration. It sends no key to the separate Osaurus loopback endpoint. The routed procedure only works where that endpoint already accepts local requests without a key. If it requires authentication or returns 401 or 403, keep the protections in place. Leave credentials out of the URL and receipts. Omit both `--osaurus-url` and `--routing-id` for direct-only checks and record routed acceptance as unverified.

**Live inference requires permission from the device owner.** Use a provisioned Snapdragon, a running 0.1.10 or newer helper and Osaurus with Raptor Q6_K at Auto (8192). Pause other requests. Choose the Hybrid ID from the helper's authenticated `/v1/models` using the [local query example](model-sharing.md#check-prompt-prefix-reuse-on-the-laptop) with `/v1/models` in place of `/metrics`. Get the provider ID from Osaurus as described above. With the default installation and Osaurus loopback port, run this in PowerShell from the checkout.

```powershell
$config = Join-Path $env:LOCALAPPDATA 'OsaurusArm64Assist/config.json'
$model = Read-Host 'Complete companion model ID'
$provider = Read-Host 'Osaurus provider ID'
$receipt = Join-Path $env:TEMP ("raptor-" + [guid]::NewGuid() + ".json")
python tools/hardware_acceptance.py --config $config --model $model --context 8192 `
    --osaurus-url http://127.0.0.1:1337 --routing-id "$provider/$model" --output $receipt
```

For the full command expect 14 passing cases and exit code zero. The tool checks the advertised profile before inference. It verifies the expected mode, context, no fallback, multiple output tokens and a timed state transfer for Hybrid. For each routed answer it requires a changed matching record, idle boundaries, the same helper instance and exactly one admission. Rerun in a quiet session if these fail. The counter detects extra requests but cannot identify a different caller acting alone on the same profile. Keep receipts private until reviewed. Record the installed versions, model hash and machine details separately.

`--quick` limits each path to arithmetic and Unicode streaming. `--context` checks the expected value without changing settings. Its default remains 2048 for fixed aliases. Older servers without admission fields can run the 2K checks with changed-record attribution only. Use the separate [long-context tests](long-context.md) to exercise actual capacity.

## Separate installed InferSSD recheck

The published InferSSD 0.1.5 package became available after this installed-build recheck. See the [November 19 follow-up](#inferssd-015-follow-up) for the original Ornith Q4 result.

InferSSD is a different inference runtime. Updating Osaurus does not update its packaged engine, change its tensor loader or turn its GPU backend into an NPU backend. The installed package tested on the same date identified **build 266**, revision **`e91c7d7a000b69ef69ee0e20fd1345254a504bd7`**. It ran as an **x64 program under Windows ARM64 emulation**. These results apply to that installed package and the tested defaults.

| Installed InferSSD check | Observed result | Interpretation |
|---|---|---|
| Original Ornith Q4, CPU / SSD-expert startup, context 512 and 4 GiB budget | Failed before readiness with missing `blk.40.ssm_conv1d.weight` | No generated answer and no valid throughput result |
| Small Qwen3 Q4_0 CPU control, context 512 | Started; arithmetic value and extracted invoice values were correct, but the answer included an equation and the object was wrapped in Markdown | Coherent inference; both strict formatting checks failed |
| Same Qwen3 with the installed default Adreno Vulkan path, context 512 | Started; both replies were garbled | Startup/device enumeration did not establish correct GPU inference |

The CPU and Vulkan controls used two short prompts, not a broad quality evaluation or a matched throughput comparison. No new machine profile was measured for these rechecks. The GPU result does not apply automatically to other backends, devices or engine settings, and no tuning outcome is claimed here.

Upstream [InferSSD PR #294](https://github.com/wici-ai/inferssd/pull/294), merged into `main` on **November 17, 2026**, changes the treatment of extra NextN/MTP blocks and addresses the same class of Qwen35MoE missing-tensor failure. **That change is not in the installed build tested above.** Its merge does not establish that this Ornith file, this Windows ARM64/emulated setup or Adreno inference will work after an update. A package containing the change needs a separate startup and correctness test; the failed installed-build result remains part of the record.

The official [Windows Vulkan engine feed](https://appapi.wici.ai/versioning/inferssd/config/latest-windows-vulkan.json) still offered build 266 / `e91c7d7` when checked on November 18. The desktop feed offered 0.1.3. This was a read-only metadata check, with no package update or update-signature validation performed; the normal engine feed had not yet supplied the November 17 fix.

## What this does not remeasure

The historical [CPU/GPU/NPU comparisons](benchmarks.md) retain their original runtime, application, context and load policies. This recheck does not provide a new speed ranking, battery claim or universal model-compatibility result. It did not rerun full Ornith NPU offload, every Ornith assistance workload, cold-boot provisioning or long-duration stress tests.

For current usage, keep the **NPU Hybrid** provider and select the shared Raptor entry. Its tested Auto context remains 8K; explicit 16K support is backed by the separate context evidence. Keep stock-engine fallback visible for unsupported architectures or explicit preferences. After future application updates, repeat request correctness and execution attribution rather than relying on a provider badge or an unchanged model listing.

## InferSSD 0.1.5 follow-up

On November 19, 2026 the original 20.22 GiB Ornith Q4 GGUF loaded and answered two prompts on the same Surface Laptop 7 with InferSSD build 294 (`da97fc9`). The published x64 Vulkan package ran under Prism from an isolated extraction. Windows validated the launcher and server signatures and the archive matched the release manifest. CPU inference used six threads, a 512-token context and a 4 GiB job commit limit. The engine skipped the unused NextN block, deferred 18.16 GiB of expert weights and read expert slices through Windows I/O rings. [Official release](https://github.com/wici-ai/inferssd/releases/tag/v0.1.5), [test evidence](../evidence/inferssd-0.1.5-windows-arm64.json).

The first launch stopped at the 1.5 GiB available-memory reserve. The successful retry used a 1 GiB runtime reserve with the same job commit limit and kept the internal expert-cache headroom setting at 1.5 GiB. The server took 8.77 seconds to become ready. The job peaked at 2.10 GiB of commit, server working set reached 2.46 GiB in samples, and system available physical memory reached a sampled low of 1.27 GiB.

| Ornith Q4 request | Input / output tokens | Prompt evaluation | Generation | First text at client | Complete response |
|---|---:|---:|---:|---:|---:|
| `17 + 25` | 28 / 3 | 4.80 s | 0.88 s, 3.41 tokens/s | 5.80 s | 5.80 s |
| Invoice `INV-2047`, USD `83.50` | 51 / 22 | 7.95 s | 8.22 s, 2.68 tokens/s | 13.29 s | 16.27 s |

The arithmetic reply was `42` and the invoice reply parsed as JSON with the expected fields. Launch time excludes both requests. Client timings include buffering and transport. These are one-off measurements of short prompts with the 512-token context, using a saved hardware profile for planning.

The small Qwen3 CPU control still returned correct values with extra formatting. The default Adreno Vulkan control still returned garbled text on both prompts. The verified path in this test is CPU plus SSD expert reads. The WiCi desktop installation continued to use its existing engine, and the test used the new package directly.
