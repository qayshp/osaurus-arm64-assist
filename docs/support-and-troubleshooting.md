# Troubleshooting and supported hardware

This is an experimental community companion for Windows ARM64 on Snapdragon. The historical acceleration evidence comes from one Snapdragon X Plus/Hexagon v73 Surface Laptop 7. It is not a universal NPU abstraction, an official Osaurus component, or proof of Intel/AMD NPU support.

## Start here

- **The tray icon is missing.** Look under the **^** arrow next to the Windows clock. If you chose **Quit Helper**, follow the [restart steps for your installer](automatic-lifecycle.md).
- **Raptor does not appear under NPU Hybrid.** Open Osaurus, check that **Raptor 0.7 4B Q6_K** has downloaded, and give Osaurus a moment to refresh its model list. Reopen the model picker. The tray can report a ready server before Osaurus finishes refreshing.
- **The first reply fails or takes a while.** Try a short question with the original Raptor model in Osaurus to check that the GGUF loads on CPU. Hybrid also needs enough free RAM for the handoff and a compatible production-signed DSP package. The first Hybrid reply includes model loading.
- **The tray cannot find an update.** The default channel checks for newer published releases with an installer and checksum. If you opted into previews, confirm that your Windows account is signed in to the GitHub CLI. [Published updates](releases.md#update-from-the-tray) · [Preview updates](releases.md#preview-updates-from-main)

For a default installation, open PowerShell and run the installed status script:

```powershell
$AssistRoot = Join-Path $env:LOCALAPPDATA 'OsaurusArm64Assist'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$AssistRoot\app\scripts\Status.ps1" -RootPath $AssistRoot -Json
```

Use the actual path for a custom installation. Run `Doctor.ps1` from the same folder to inspect runtime integrity and signed DSP registration. It prints one row for each check and names the first thing to fix. These checks help diagnose setup. A successful model test establishes NPU execution. [What each check needs](hardware-checklist.md)

## Execution choices

| Profile mode | Intended split | Historical evidence | Main tradeoff |
|---|---|---|---|
| `cpu` | CPU execution | All tested models | Often best sustained decode; large mapped models can page heavily |
| `npu` | Normal Hexagon layer offload with CPU host/fallback work | Small Qwen and Raptor | Fast prompt processing; decode can be slower; model operations/types must be supported |
| `hybrid` | NPU prompt/first token, one state copy, CPU continuation | Raptor 0.7 4B Q6_K, `spark2_5` | Two model/context objects, larger RAM/startup cost; state compatibility must be checked |
| `cpu-experts` | Routed expert math/tensors on CPU, supported remaining work on NPU | Ornith 1.5 35B-A3B Q4_K_M and Q2_K, `qwen35moe` | Can aid input-heavy work while slowing long generation |
| `gpu` | Normal Adreno OpenCL offload with CPU host/fallback work | Earlier Qwen and Raptor comparisons | Supported types and dispatch/memory costs matter; no universal advantage |
| `gpu-experts` | Expert tensors/operations on CPU, eligible remaining work on OpenCL | Earlier Ornith CPU/OpenCL experiments | The measured large-Q4 and Q2 cases were slower than CPU |

These describe the tested execution strategies, not permission to assume an arbitrary GGUF works in every mode. A new model, quantization, architecture, cache type or runtime revision needs its own load, correctness and performance tests. The benchmarked state handoff uses the same model weights, architecture and context/cache configuration in both contexts; it does not establish a portable on-disk session format between unrelated versions or devices.

Adreno OpenCL results are retained in [the benchmark record](benchmarks.md). A GPU-prefill/CPU-generation handoff was not established. Historical execution is separate from current companion acceptance, and GPU assistance must not be advertised merely because a DLL can enumerate an adapter.

## Installable software and machine prerequisites are separate

The user-level companion can be reinstalled independently of model files and device drivers. Follow the root README and checked-in lifecycle scripts for the actual commands and current command names. The server entry point is:

```powershell
python -m osaurus_arm64_assist serve --config <configuration.json> --host 127.0.0.1 --port 8082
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

Use `scripts/Status.ps1 -RootPath <installation> -Json` to inspect `idle_policy`, or read the companion's `GET /health` response. Its `seconds` value is the effective interval, with zero disabling automatic idle expiry. The `status` explains where it came from:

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

The helper runs one reply at a time. A second `POST /v1/chat/completions` while a reply is active returns HTTP 429 with `Retry-After: 1` and the error type `rate_limit_error`. Osaurus retries or shows the error. Extend `queue_seconds` (0 to 60, 0 by default) to let the second request wait for the slot instead. After the wait it still returns 429.

`GET /health` reports `busy: true` while a reply holds the slot. The tray menu shows **Busy — a reply is running** at the same time.

A request that cannot allocate memory returns HTTP 503 with code `memory_pressure`. The tray menu shows **Low memory — free …** when free physical RAM is below `memory_floor_mib`. Release memory with **Unload model**, or close an app, then retry. [Memory policy and the shared floor](model-sharing.md)

## When automatic startup or shutdown differs from expectations

Companion 0.1.2 enables a hidden, per-user login watcher by default. It starts the companion server when the official Store Osaurus app is running in the same Windows user session, and stops the server/model workers after a true app exit and short confirmation delay. A minimized window or a window closed to the system tray still belongs to a running app, so the companion stays available; its separate idle policy can release model weights meanwhile.

The watcher remains signed in and waiting for the next app launch. It consumes some memory even while no model is loaded. It preserves existing Osaurus shortcuts and the app's own launch-at-login preference. See [automatic lifecycle](automatic-lifecycle.md) for the startup entry and controls.

`Stop.ps1` stops the watcher first so it cannot immediately restart a server you deliberately stopped. Its owned login shortcut remains for future sign-ins. Use `Disable-AutoStart.ps1` to remove automatic startup persistently and stop the watcher plus its managed server; untracked manual servers are preserved. `Start.ps1` starts a manual server, while `Enable-AutoStart.ps1` resumes the watcher for the current sign-in session. `Install.ps1 -NoAutoStart` selects an advanced manual installation, and `auto_start: false` is included in configuration backup/restore. Updates also respect an entry disabled in Windows Startup Apps.

Model discovery is refreshed automatically after the managed server becomes ready. If a provider is unavailable, inspect `Status.ps1 -Json` and the companion logs for readiness or identity errors. A similarly named executable outside the verified Store app or another Windows user session is not the intended lifecycle signal. Keep Osaurus running while using the companion from another client.

## What clean removal should preserve

The uninstaller removes the helper's own provider and credential, processes, installation folder and Windows registrations. It preserves model files, conversations, other providers, driver packages and signed DSP provisioning. Builds with Windows registration also remove the helper's Start and Installed apps entries. If an Osaurus agent or default still selects a helper model, select a different model there before uninstalling.

If the user edited provider/configuration data after setup, removal should detect the change rather than blindly restoring an old global configuration. Reinstallation should use the lock file and a fresh owned environment, without requiring the original experiment workspace.

## What has not been established

Broad model quality, strict JSON/schema enforcement for every model, all tool-call formats, multimodal inputs, large contexts, sleep/resume, every Windows/Qualcomm driver combination, energy per response, long-duration stability and support on other NPU vendors require separate evidence. JSON Schema output accepts a small subset only: object root, typed properties, `required`, `enum`, `additionalProperties: false` and arrays. It rejects `$ref`, `oneOf`, `anyOf`, `allOf` and other keywords. Consult the project's current tests and release notes for companion behavior; historical performance data alone is not an acceptance certificate.
