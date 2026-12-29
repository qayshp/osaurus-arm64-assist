<p align="center"><img src="assets/OsaurusArm64Assist.png" width="96" alt="Osaurus ARM64 Assist egg icon"></p>

# Osaurus ARM64 Assist

An experimental helper for running **Raptor Hybrid** in Osaurus on Snapdragon Windows laptops. On the Hybrid route, Qualcomm Hexagon processes the prompt and first token, then the CPU continues the reply. Pick **NPU Hybrid** to try it with the Raptor model you already downloaded. Osaurus still manages your chats, downloads and settings.

[Quick start](#quick-start-with-existing-models) · [Which engine answered?](docs/support-and-troubleshooting.md#check-which-engine-answered) · [Build status](docs/status.md) · [Roadmap](ROADMAP.md) · [Developer setup](CONTRIBUTING.md) · [Agent guide](AGENTS.md)

The [build comparison](docs/status.md#establish-your-starting-point) distinguishes the public installer from newer source features. Reading an installed copy? Open the [full repository](https://github.com/qayshp/osaurus-arm64-assist) for `AGENTS.md`, tests and benchmark files omitted from the installer.

## Why try it?

Raptor Hybrid is worth trying for longer prompts, such as summarizing a document or pulling facts from it. In a warm test on a 16 GB Surface Laptop 7 with 512 input tokens and 128 output tokens, Hybrid cut the time to first text from **4.44 s to 0.86 s** and the time to a complete reply from **13.21 s to 9.48 s**. In a separate short-answer test that included loading, CPU got to the answer sooner (**5.26 s vs. 21.96 s**) and used less peak memory (**7.21 GiB vs. 10.37 GiB**). Select the regular local Raptor model when you want to use the CPU. [Benchmarks, including slower runs and failures](docs/benchmarks.md)

## Prerequisites

- **A Snapdragon PC running Windows 11 ARM64**, with a compatible Qualcomm Hexagon NPU and OEM drivers. Hardware tests used one Surface Laptop 7 with Snapdragon X Plus and Hexagon v73.
- **Osaurus for Windows from the Microsoft Store**. Open it once and complete its initial setup. [Osaurus installation guide](https://docs.osaurus.ai/windows/installation)
- **Native ARM64 Python 3.11 or newer** with `pip` and `venv`. Choose a Windows ARM64 installer. [Python downloads](https://www.python.org/downloads/windows/)
- **A trusted signed DSP package** for the code that runs on the NPU. The Surface used in the benchmarks already had a compatible package registered. Helper setup downloads the pinned runtime for your Windows account. Machine-wide DSP provisioning is a separate step. [What signed provisioning requires](docs/support-and-troubleshooting.md#installable-software-and-machine-prerequisites-are-separate)

Check your PC against the [hardware checklist](docs/hardware-checklist.md) before setup. The [installed diagnostics](docs/support-and-troubleshooting.md#start-here) help identify setup problems afterward.

This is community alpha software. Performance and compatibility depend on your model, drivers and available RAM. On the tested laptop, larger models and contexts sometimes came close to exhausting physical memory. [Support and troubleshooting](docs/support-and-troubleshooting.md)

## Quick start with existing models

1. In Osaurus, download **Raptor 0.7 4B Q6_K** if you do not already have it.
2. On [GitHub Releases](https://github.com/qayshp/osaurus-arm64-assist/releases), open the newest release with Windows ARM64 installer assets. Download its `.exe` and matching `.sha256` file. [Verify the checksum](docs/releases.md), then run the executable and press **Enter** at the setup prompt. Setup connects the helper to Osaurus for your Windows account.
3. Open Osaurus and look for the **NPU Hybrid** hatchling icon in the Windows notification area, including the `^` overflow menu. When the tooltip says **Ready**, pick the Raptor model under **NPU Hybrid** and ask for a short sentence. The first request can take longer while the model loads. If the entry takes a moment to appear, reopen the model picker. [Tray states and troubleshooting](docs/automatic-lifecycle.md#tray-status-and-advanced-models)
4. [Check which engine answered](docs/support-and-troubleshooting.md#check-which-engine-answered). On 0.1.8 or later, read **Last reply** in the tray menu. Osaurus can handle the request itself if it already holds a model or the requested settings exceed the helper's limits.

The helper reads your existing model file and follows supported settings from Osaurus. Try **Auto** for context first. Raptor Hybrid uses **8K** in Auto, with **16K** available as an explicit choice. The 16K test left little free RAM on the tested Surface. Set idle unload in **Osaurus → Settings → Models → Local engine**. [Context results](docs/long-context.md) · [How models and settings are shared](docs/model-sharing.md) · [Idle policy](docs/idle-policy.md)

## Use, update, or remove the helper

- **Start and stop.** The watcher follows Osaurus. Right-click **NPU Hybrid → Quit Helper** to release its model memory and stop the helper. Osaurus stays open. On 0.1.7 or later, open **Osaurus ARM64 Assist** in Windows Start to resume. See [older versions and preview tray controls](docs/automatic-lifecycle.md#tray-status-and-advanced-models) for details.
- **Update.** The helper checks for published releases by default. The tray shows the installed version from 0.1.9 onward and the installed build number when available from 0.1.10 onward. Right-click **NPU Hybrid → Check for updates**, then choose **Install update** if offered and confirm in setup. To follow successful builds of `main` on a test laptop, enable [preview updates](docs/releases.md#preview-updates-from-main).
- **Uninstall.** In Osaurus, switch any agent or default that uses **NPU Hybrid** to another model. On 0.1.7 or later, use **Settings → Apps → Installed apps → Osaurus ARM64 Assist → Uninstall**. For 0.1.6 or a configuration backup, use the installed uninstall script below. Existing chats and downloaded model files stay in Osaurus.

<details>
<summary>PowerShell commands for installed copies</summary>

Define these paths first. Set `$AssistRoot` to your installation directory if you chose a different one.

```powershell
$AssistRoot = Join-Path $env:LOCALAPPDATA 'OsaurusArm64Assist'
$AssistScripts = Join-Path $AssistRoot 'app\scripts'
$AssistPython = Join-Path $AssistRoot '.venv\Scripts\python.exe'
$AssistConfig = Join-Path $AssistRoot 'config.json'
```

Use either of these commands if you need diagnostics.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $AssistScripts 'Status.ps1') -RootPath $AssistRoot -Json
powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $AssistScripts 'Doctor.ps1') -RootPath $AssistRoot -Json
```

To release the currently loaded model, run the unload command.

```powershell
& $AssistPython -m osaurus_arm64_assist unload --config $AssistConfig
```

To uninstall and save a configuration backup, run the uninstall command.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $AssistScripts 'Uninstall.ps1') -RootPath $AssistRoot -KeepConfig
```

`-KeepConfig` saves a backup alongside the installation directory. For a default install, the filename is `%LOCALAPPDATA%\OsaurusArm64Assist.config-backup.json`. The backup includes local settings and model paths and omits the API key. Use `-BackupPath` to choose another file outside the installation directory. To restore it on a fresh installation, run the source installer with `-ConfigBackup <file>`. [Manual startup and shutdown](docs/automatic-lifecycle.md#disable-automatic-management)

</details>

## What the tests cover

In the `0.1.4` companion recheck on Osaurus for Windows `1.0.4.0`, Raptor Hybrid passed seven checks directly and the same seven through Osaurus at Auto 8K. The cases covered streaming, conversation history, extraction, tools and JSON-object output. Execution metrics verified the route on each request. Unsupported settings may delegate a request to Osaurus's regular engine, so use metrics when checking which engine ran an answer. [Versioned compatibility results](docs/osaurus-1.0.4-compatibility.md) · [Hardware acceptance](docs/companion-acceptance.md)

**Advanced → Show experimental models** exposes other execution profiles, including the CPU-experts-plus-NPU experiments on Ornith. Benefits varied by workload. The native alpha covers text chat and tested tool/JSON-object formats. Other models, drivers, longer sessions and battery life require their own tests. [Execution modes and support limits](docs/support-and-troubleshooting.md#execution-choices)

## Install from a source checkout

<details>
<summary>Source setup and manual installation</summary>

Install Git and use a Windows PowerShell terminal. Run setup from a checkout outside the destination folder. Each `-ExecutionPolicy Bypass` applies to its new PowerShell process.

```powershell
git clone https://github.com/qayshp/osaurus-arm64-assist.git
Set-Location .\osaurus-arm64-assist

$AssistRoot = Join-Path $env:LOCALAPPDATA 'OsaurusArm64Assist'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Install.ps1 -RootPath $AssistRoot -ConnectOsaurus
```

If Python detection fails, pass `-PythonPath` with the full path to your ARM64 `python.exe`. For manual-only setup, add `-NoAutoStart`. Setup verifies the pinned runtime and Python dependencies, and creates an installation-specific API key. Existing owned provider registrations upgrade in place. [Provider labels and recovery](docs/provider-label.md) · [Development without installing the helper](CONTRIBUTING.md#source-checks)

</details>

## Reproducibility and evidence

- [Benchmark tables](docs/benchmarks.md), [methodology](docs/methodology.md) and [machine-readable evidence](evidence/) preserve slower and failed runs, startup and memory results, exact workloads and token counts.
- [Experiment history](docs/experiment-history.md) traces the work from the original [llama.cpp Windows Hexagon PR](https://github.com/ggml-org/llama.cpp/pull/29052) through Qwen, Raptor and Ornith.
- [Standalone tests](docs/standalone-experiments.md) cover InferSSD, BigMoeOnEdge and the separate GenieX server. [Archived test source](experiments/README.md) explains which historical fixtures to consult and which checks to use now.
- [Release checks and installer build](docs/releases.md) document installer validation. Hardware inference is verified separately on the laptop.

<details>
<summary>Reproduce the fixed-token comparison</summary>

Define `$AssistPython` and `$AssistConfig` as shown in the installed-copy commands above. Create fixed aliases that use the existing Raptor GGUF. Use the exact file stem from `models discover` or supply `--path` to disambiguate. These commands change the installed profile list. Use unused IDs. Fixed profiles bypass the Osaurus residency check, so release other models before testing and keep prompt reuse off for this comparison.

```powershell
& $AssistPython -m osaurus_arm64_assist models add --config $AssistConfig --id raptor/cpu --mode cpu --osaurus-model Raptor-0.7-4B-Q6_K --settings-source fixed --context 2048 --threads 6 --batch-threads 10 --batch 512 --microbatch 512 --repack
& $AssistPython -m osaurus_arm64_assist models add --config $AssistConfig --id raptor/npu --mode npu --osaurus-model Raptor-0.7-4B-Q6_K --settings-source fixed --context 2048 --threads 6 --batch-threads 10 --batch 512 --microbatch 512 --power-mode balanced --repack
& $AssistPython -m osaurus_arm64_assist models add --config $AssistConfig --id raptor/hybrid-fixed --mode hybrid --osaurus-model Raptor-0.7-4B-Q6_K --settings-source fixed --context 2048 --threads 6 --batch-threads 10 --batch 512 --microbatch 512 --power-mode balanced --repack
```

Wait for the running helper to refresh its inventory and confirm the aliases using [the authenticated report command](docs/model-sharing.md#check-prompt-prefix-reuse-on-the-laptop) with `/sync`. Use a fresh output path for each mode.

```powershell
$AssistResult = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'raptor-hybrid-fixed.json'
& $AssistPython -m osaurus_arm64_assist benchmark --config $AssistConfig --model raptor/hybrid-fixed --output $AssistResult --prompt-tokens 512 --generated-tokens 128 --repetitions 3 --warmup 1 --seed 42
```

Repeat the benchmark for each mode using separate output files. The synthetic token IDs give the same amount of work to each mode. See the [methodology](docs/methodology.md) for how the timings are measured and the [model-sharing reference](docs/model-sharing.md#fixed-profiles-for-experiments) for other fixed settings.

For original Ornith Q4, use `--osaurus-model Ornith-1.5-35B-Q4_K_M --settings-source fixed --no-repack` with separate `cpu` and `cpu-experts` profiles and otherwise matching settings. Large models can use substantial RAM. `models remove --config ... --id ...` removes an alias and leaves its weights on disk.

To check the answer path as well as performance, use the fixed Hybrid profile registered above. This loads that profile and checks arithmetic, a JSON object and a forced tool call. Find other profile IDs with `models list`.

```powershell
& $AssistPython -m osaurus_arm64_assist self-test --config $AssistConfig --model raptor/hybrid-fixed --json-object --tools
```

The runtime lock pins GenieX **0.11.0** and the native-file hashes. The Python declarations target that runtime's llama.cpp core revision `93cf736a8d1d46aa922e27eb64aa712bcd5ebc30`. Keep the runtime and its matching DSP interface together. `requirements.lock` pins the Python distributions and hashes.

</details>

## Contributing and upstream coordination

Follow [CONTRIBUTING.md](CONTRIBUTING.md) for tests and public evidence. [Upstream contribution routes](docs/upstream.md) and the [native integration proposal](docs/native-integration-proposal.md) document how this external helper relates to Osaurus.

The companion uses the [MIT license](LICENSE). Downloaded runtimes, dependencies, embedded templates and model weights retain their own terms. [Third-party notices](THIRD_PARTY_NOTICES.md)
