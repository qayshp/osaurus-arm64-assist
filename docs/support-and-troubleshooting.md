# Troubleshooting and supported hardware

This is an experimental community companion for Windows ARM64 on Snapdragon. The historical acceleration evidence comes from one Snapdragon X Plus/Hexagon v73 Surface Laptop 7. It is not a universal NPU abstraction, an official Osaurus component, or proof of Intel/AMD NPU support.

## Start here

- **The tray icon is missing.** Look under the **^** arrow next to the Windows clock. If you chose **Quit Helper**, follow the [restart steps for your installer](automatic-lifecycle.md).
- **Raptor does not appear under NPU Hybrid.** Open Osaurus, check that **Raptor 0.7 4B Q6_K** has downloaded, and give Osaurus a moment to refresh its model list. Reopen the model picker. The tray can report a ready server before Osaurus finishes refreshing.
- **The first reply fails or takes a while.** The first Hybrid request loads two contexts and needs a compatible signed DSP package. Try a short question with the original Raptor model to check that Osaurus can load the file. Then wait for Osaurus to release the model before [checking the Hybrid route](#check-which-engine-answered).
- **The tray cannot find an update.** The default channel checks for newer published releases with an installer and checksum. If you opted into previews, confirm that your Windows account is signed in to the GitHub CLI. [Published updates](releases.md#update-from-the-tray) · [Preview updates](releases.md#preview-updates-from-main)

Open PowerShell and run the installed checks. For a custom installation, change `$AssistRoot` first.

```powershell
$AssistRoot = Join-Path $env:LOCALAPPDATA 'OsaurusArm64Assist'
$AssistPython = Join-Path $AssistRoot '.venv\Scripts\python.exe'
$AssistConfig = Join-Path $AssistRoot 'config.json'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$AssistRoot\app\scripts\Status.ps1" -RootPath $AssistRoot -Json
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$AssistRoot\app\scripts\Doctor.ps1" -RootPath $AssistRoot -Json
```

`Status.ps1` checks the watcher and server identity. A healthy server can have `model_ready: false` while waiting for its first request or after an idle unload. `Doctor.ps1` reports runtime hashes, the catalog signature, driver inventory and a DSP registration hint. Keep these reports private unless you have removed local paths and identifiers.

On builds with the expanded diagnostics, the Python command below prints one row per check and suggests what to fix first. The PowerShell report includes these under `companion.checks` and `companion.first_fix`. [Hardware checklist](hardware-checklist.md) · [Build and release differences](status.md)

```powershell
& $AssistPython -I -m osaurus_arm64_assist doctor --config $AssistConfig
```

## Check which engine answered

Ask for a short sentence under **NPU Hybrid**. On [builds with Last reply](status.md#establish-your-starting-point), open the helper's tray menu. **Hexagon → CPU** means the helper transferred the prompt state to the CPU. **Osaurus** means the source engine handled the request. The model shown as loaded now can differ from the one that answered. On older builds, use [the metrics command](model-sharing.md#check-prompt-prefix-reuse-on-the-laptop) immediately after your request.

Starting with 0.1.10, **Last reply** includes short suggestions for common fallbacks. If you see **model held**, check Osaurus for busy or pinned models. Wait for release or unload them in Osaurus when safe. For **context full**, try a new chat or lower the requested reply length. For **unsupported feature**, compare with a short plain text chat without tools or attachments. The helper leaves the original request and your Osaurus settings intact. Osaurus does not report its load time to the helper.

To test the running helper directly, use the variables above. List its profiles and find the synchronized Raptor entry with `mode` set to `hybrid`. A profile already listed as `osaurus` will delegate.

```powershell
$Profiles = & $AssistPython -I -m osaurus_arm64_assist models list --config $AssistConfig | ConvertFrom-Json
$Profiles | Select-Object id, mode, synced
```

Enter its full `id`, including any `osaurus/` prefix, when prompted below. This makes a separate request and loads the model if necessary.

```powershell
$ProfileId = Read-Host 'Helper profile ID'
& $AssistPython -I -m osaurus_arm64_assist self-test --config $AssistConfig --model $ProfileId
```

Check `arithmetic_correct` for the answer and `assist` for the execution route. A correct answer alone leaves the route unknown.

| Result | Interpretation |
|---|---|
| `actual_mode: hybrid` and `metrics.state_bytes` greater than zero | The worker copied state from the Hexagon context to the CPU context for continuation. |
| `actual_mode: hybrid` and `metrics.state_bytes` equal to zero | No transfer occurred. A request capped at one token can finish on Hexagon. Allow a longer reply to test the handoff. |
| `actual_mode: osaurus-native` | Osaurus chose its own device. Check `fallback_reason` and `source_model`. |
| `actual_mode: cpu` | The helper used its CPU worker. Check `requested_mode` and `fallback_reason` for an explicit fallback. |

For a request sent through Osaurus, read the authenticated [`/metrics` endpoint](model-sharing.md#check-prompt-prefix-reuse-on-the-laptop) immediately afterward. The same fields appear under `last_request`. Only the latest record is retained, so check the model and make sure the record changed before drawing a conclusion. The optional `self-test --tools` and `--json-object` checks make additional requests. The report's `assist` field describes only the arithmetic request.

For a controlled test on 0.1.10 or later, take an idle snapshot before and after a single request in a quiet session. Require the same `instance_id`, `busy: false` and an increase of exactly one in `inference_sequence`. The counter includes admitted chats and benchmarks, even if they fail. Also require a new matching `last_request` with the expected route and handoff. The counter alone cannot identify the caller.

On a synchronized profile, `osaurus_residency_policy` means Osaurus already holds a model or is keeping one loaded. Even an idle model can trigger this before a new helper worker starts. Wait for Osaurus to unload it, or release it in Osaurus, then retry. **Unload model** in the helper tray releases only the helper's worker. `osaurus_residency_unavailable` means the helper could not confirm Osaurus's model state. [Model routing and settings](model-sharing.md#which-route-actually-runs)

## Execution choices

| Profile mode | Intended split | Historical evidence | Main tradeoff |
|---|---|---|---|
| `cpu` | CPU execution | All tested models | Often best sustained decode; large mapped models can page heavily |
| `npu` | Normal Hexagon layer offload with CPU host/fallback work | Small Qwen and Raptor | Fast prompt processing; decode can be slower; model operations/types must be supported |
| `hybrid` | NPU prompt/first token, one state copy, CPU continuation | Raptor 0.7 4B Q6_K, `spark2_5` | Two model/context objects, larger RAM/startup cost; state compatibility must be checked |
| `cpu-experts` | Routed expert math/tensors on CPU, supported remaining work on NPU | Ornith 1.5 35B-A3B Q4_K_M and Q2_K, `qwen35moe` | Can aid input-heavy work while slowing long generation |
| `gpu` | Adreno OpenCL offload with CPU host and fallback work | Earlier Qwen and Raptor comparisons, [Ornith Q2_K OpenCL](../evidence/ornith-q2-comparison.json) with `cpu_experts: false` | The Q2_K fixed-token run finished slower than CPU |
| `gpu-experts` | Expert tensors and operations on CPU, eligible remaining work on OpenCL | [Ornith Q4_K_M with CPU experts](../evidence/ornith-q4-earlier-opencl.json) | Both the fixed-token test and extraction finished slower than CPU |

These describe the tested execution strategies, not permission to assume an arbitrary GGUF works in every mode. A new model, quantization, architecture, cache type or runtime revision needs its own load, correctness and performance tests. The benchmarked state handoff uses the same model weights, architecture and context/cache configuration in both contexts; it does not establish a portable on-disk session format between unrelated versions or devices.

Adreno OpenCL results are retained in [the benchmark record](benchmarks.md). A GPU-prefill/CPU-generation handoff was not established. Historical execution is separate from current companion acceptance, and GPU assistance must not be advertised merely because a DLL can enumerate an adapter.

## Installable software and machine prerequisites are separate

The [per-user installation](../README.md#install-from-a-source-checkout) can be replaced independently of model files and drivers. Use [the installed lifecycle scripts](automatic-lifecycle.md#disable-automatic-management) for normal startup. For foreground diagnostics, first stop any managed server. In the same PowerShell session as above, run the following command. It reads the configured port and runs until interrupted with **Ctrl+C**.

```powershell
& $AssistPython -I -m osaurus_arm64_assist serve --config $AssistConfig
```

The original Osaurus local API uses port 1337. A separately installed GenieX provider may use 8081. This companion defaults to 8082 so it need not replace either. Explicit profile names and provider model IDs let a user select assistance; merely downloading a GGUF into Osaurus does not activate the companion.

Reproducibility requires all of the following:

1. **Windows ARM64 and an appropriate Snapdragon NPU stack.** Apply official manufacturer/Windows updates through their normal supported route. A different Qualcomm hardware-driver installer is not an inference-runtime dependency to apply casually.
2. **Trusted signed DSP provisioning.** Catalog/INF registration may require administrator rights and is distinct from a per-user runtime folder. The tested Surface already had the production-signed GenieX 0.7 HTP package registered when the helper's pinned 0.11 runtime succeeded. A working model response on the NPU is the check for a fresh installation. [What was registered on the test laptop](experiment-history.md#official-updates-and-signed-runtime-provisioning)
3. **A matched native runtime.** Use the lock file and official release assets. Keep host stubs, GGML libraries, HTP interface and DSP payload together. Do not copy a newer `.so` or DLL into an older bundle because the name matches.
4. **An appropriate ARM64 Python/runtime environment.** Use the install script's prerequisite check and pinned dependencies. An x64 Python process is not a native ARM64 host for these DLLs.
5. **A separately acquired compatible model.** Models are not included here. Record the exact GGUF hash and follow the publisher's license and access conditions.
6. **An actual bounded NPU execution test.** Enumeration, signatures, successful package extraction, CI and API health are not substitutes for a model executing correctly on the physical NPU.

Do not use test-signing, trust-store modifications or Secure Boot changes as the community setup path. The historical successful path used production signing. No binary or model redistribution in this repository implies rights to redistribute every component in a downloaded vendor archive.

## When loading fails

- Confirm CPU mode can load the same GGUF with the chosen context and memory policy. A default repacking path can need a large extra private allocation.
- Verify the exact architecture and tensor quantizations are supported by the pinned backend. Smaller IQ quantizations are not automatically supported on Hexagon because Q2_K happens to be.
- Distinguish physical RAM, system commit, pagefile and NPU mapping address space. The system's DDR RAM is shared with CPU, GPU, NPU and applications; there is no independent extra Adreno VRAM pool to add to the laptop's RAM.
- Preserve the first concrete loader/driver error and classify the run as failed or incomplete. Do not turn a timeout or missing answer into a throughput result.
- A `fastrpc_mmap` failure can suggest a mapping constraint, but does not establish a universal hardware capacity limit. Follow the exact runtime's official documentation rather than applying unbounded virtual-session or mapping experiments automatically.
- Close optional apps manually when appropriate. Do not kill essential services, security tools, connectivity or another person's work to fit a model. The companion does not need a general service-disable recipe.

An existing provider or model can be left available while an experimental companion profile is tested. Use a distinct loopback endpoint and model name. A fallback should be explicit and observable, so an unnoticed CPU fallback is not reported as an NPU speed measurement.

## When assistance is slower

Compare complete responses at equal token counts, and show startup separately. NPU prefill can win while token generation loses. Small answers may not repay a state copy, and short prompts may not amortize accelerator setup. A larger context, another app, paging or thermal changes can alter the result.

For the handoff mode, measure both contexts' startup and memory. The Raptor prototype warmed to 9.48 s for a fixed request but took 21.96 s from backend initialization to its first tiny control answer. That is why a warm benchmark alone cannot justify enabling it automatically for every request or model.

## When a model stays loaded or unloads sooner than expected

Companion 0.1.1 follows **Osaurus → Settings → Models → Local engine → Idle unload** by default. Choose the interval there, including **Never unload**. Existing configurations without `idle_source` also use this behavior after upgrading. The companion checks for changes about every five seconds; changing the preference in Osaurus does not require a companion restart.

Inspect `idle_policy` in the [installed status output](#start-here) or the companion's `GET /health` response. The `seconds` value is the effective interval, with zero disabling automatic idle expiry. The `status` field identifies its source.

| Status | Meaning |
|---|---|
| `live` | The latest read obtained a valid Osaurus preference |
| `cached` | Osaurus could not be read; the last valid value for that endpoint remains in use |
| `fallback` | No usable Osaurus value is available; `idle_seconds` supplies the fallback, 300 seconds by default |
| `fixed` | An advanced `idle_source: "fixed"` override deliberately uses the companion's own interval |

An `error` code identifies a failed read, invalid response or cache-write problem without exposing credentials or the full Osaurus settings. A local Osaurus access-key requirement can produce `http_401` or `http_403`; the reader can reuse an existing `OSAURUS_API_KEY` environment variable inherited by the companion. Network failures keep a valid cached value, including **Never unload**. The cache is retained across companion restarts and is scoped to its source endpoint.

The timer measures activity in the companion worker, so native-model activity elsewhere in Osaurus does not keep that worker warm. Health checks, model-list requests and preference polls do not reset it. Inference is protected from idle expiry; model switching, explicit unload/stop and the memory-pressure guard can still release a worker. To release its weights immediately, choose **Unload model** in the tray menu or use the companion `unload` command from the README.

The preference reader uses an internal Windows app API observed on Osaurus 1.0.3, with bounded read-only requests and validated fallback behavior. See [the idle-policy reference](idle-policy.md) for discovery, authentication and advanced configuration. The earlier 0.1.0 acceptance receipts describe that earlier package and are unchanged.

## When the helper is busy or low on memory

Chat requests, including delegated requests, share one slot with benchmarks. By default, a second request while the slot is occupied returns HTTP 429 (`rate_limit_error`). The client decides whether to retry. Wait for the active reply or benchmark to finish before resubmitting. [Builds with busy feedback](status.md#establish-your-starting-point) added the `Retry-After: 1` header, queue setting and tray controls described below.

To allow a short wait, set `queue_seconds` in the installed `config.json` to a whole number from 0 to 60. Zero disables waiting. A waiting request proceeds if it acquires the slot and returns 429 if the wait expires. `GET /health` reports `busy: true` while the slot is held. A manual unload during inference returns HTTP 409 and leaves the worker running.

The tray's **Low memory** warning uses available physical RAM. The worker checks available system commit, which includes page-file capacity. Both compare against `memory_floor_mib` (512 MiB by default). A new load below the commit floor returns HTTP 503 with `memory_pressure`. The guard can also stop a running worker if available commit falls below that floor. Free memory before retrying. A separate 503 during a preview update means setup has reserved the server.

## When automatic startup or shutdown differs from expectations

Companion 0.1.2 enables a hidden, per-user login watcher by default. It starts the companion server when the official Store Osaurus app is running in the same Windows user session, and stops the server/model workers after a true app exit and short confirmation delay. A minimized window or a window closed to the system tray still belongs to a running app, so the companion stays available; its separate idle policy can release model weights meanwhile.

The watcher remains signed in and waiting for the next app launch. It consumes some memory even while no model is loaded. It preserves existing Osaurus shortcuts and the app's own launch-at-login preference. See [automatic lifecycle](automatic-lifecycle.md) for the startup entry and controls.

`Stop.ps1` stops the watcher first so it cannot immediately restart a server you deliberately stopped. Its owned login shortcut remains for future sign-ins. Use `Disable-AutoStart.ps1` to remove automatic startup persistently and stop the watcher plus its managed server; untracked manual servers are preserved. `Start.ps1` starts a manual server, while `Enable-AutoStart.ps1` resumes the watcher for the current sign-in session. `Install.ps1 -NoAutoStart` selects an advanced manual installation, and `auto_start: false` is included in configuration backup/restore. Updates also respect an entry disabled in Windows Startup Apps.

Model discovery is refreshed automatically after the managed server becomes ready. If a provider is unavailable, inspect `Status.ps1 -Json` and the companion logs for readiness or identity errors. A similarly named executable outside the verified Store app or another Windows user session is not the intended lifecycle signal. Keep Osaurus running while using the companion from another client.

## What clean removal should preserve

The uninstaller removes the helper's own provider and credential, processes, installation folder and Windows registrations. It preserves model files, conversations, other providers, driver packages and signed DSP provisioning. Builds with Windows registration also remove the helper's Start and Installed apps entries. If an Osaurus agent or default still selects a helper model, select a different model there before uninstalling.

If the user edited provider/configuration data after setup, removal should detect the change rather than blindly restoring an old global configuration. Reinstallation should use the lock file and a fresh owned environment, without requiring the original experiment workspace.

## What has not been established

The native `json_schema` response format supports a strict subset with an object root, typed properties, `required`, scalar `enum` values, `additionalProperties: false` and arrays with typed `items`. The grammar allows up to six optional properties per object. Keywords such as `$ref`, `oneOf`, `anyOf` and `allOf` fail native request validation. A synchronized profile can delegate such a request to Osaurus with `unsupported_request_features`. A fixed native profile rejects it. Check the actual route before attributing a successful response to the native decoder.

Broad model quality, schema enforcement across models, other tool formats, multimodal inputs, larger contexts, sleep/resume, driver combinations, energy use, long sessions and other NPU vendors require separate evidence. Compare [versioned hardware results](companion-acceptance.md) with the [build you have](status.md).
