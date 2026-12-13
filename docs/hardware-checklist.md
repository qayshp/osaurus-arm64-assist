# Hardware and software checklist

Use this checklist before installing Raptor Hybrid. The checks for the installed helper and its execution route come after setup. See [project status](status.md) for differences between source, preview and published builds.

The tested machine was one Surface Laptop 7 with a Snapdragon X Plus, Hexagon v73, 16 GB of RAM and Windows 11 ARM64. Other Snapdragon X models are plausible, but they are not tested. Intel and AMD NPUs are not supported. [Support limits](support-and-troubleshooting.md)

| Item | Why it matters | If it fails |
|---|---|---|
| Windows 11 ARM64 | The pinned runtime contains ARM64 DLLs and an ARM64 host stub | Stop. An x64 Windows PC cannot load them |
| Snapdragon X CPU and Hexagon NPU | The NPU payload targets Qualcomm Hexagon | Use CPU mode, or a different PC |
| 16 GB of RAM recommended | The handoff keeps two model contexts in RAM | Close unused apps or reduce the context. Smaller systems need their own tests |
| Enough free disk | The GGUF, the runtime and the Python environment take space | Free space before you start |
| A current NPU driver | The driver carries the Hexagon firmware interface | Install Windows and OEM updates |
| A trusted signed DSP package | The NPU code must be signed to run | Ask your OEM, or use CPU mode |
| Osaurus for Windows from the Store | The helper registers a provider in it | Install it and finish its setup |
| Raptor 0.7 4B Q6_K, or another tested model | Only tested model and quantizer pairs are supported | Download Raptor, or use CPU mode |
| Native ARM64 Python 3.11 or newer | The server and the installer run on it | Install the ARM64 build from python.org |
| A free local port | The companion serves on `127.0.0.1:8082` by default | Identify the listener before [changing ports](#check-python-and-the-port) |
| Access to GitHub and a Python package index | Ordinary setup downloads the Qualcomm runtime and hash-locked Python wheels | Check access to the downloads if installation stalls |

## Check Windows and the processor

Open **Settings → System → About**.

1. Read **System type**. It must say **64-bit operating system, ARM-based processor**.
2. Read **Processor**. It must name a Snapdragon X chip.
3. Read **Installed RAM**. 16 GB is the tested size. Less memory is not covered by the evidence.

If **System type** says x64, this PC cannot run the native helper. Do not install it.

## Check memory and disk

1. Open **Task Manager → Performance → Memory**. Look at **Available**. A large model needs several GB free before it loads.
2. Open **Settings → System → Storage**. Keep space for the model file, the pinned runtime and the Python environment.

The Hybrid profile peaked at 10.37 GiB of full working set on the tested laptop. Available physical memory briefly fell to about 12 MiB. Close unused apps before the first load. [Memory measurements](methodology.md#memory-measurements)

The expanded `doctor` checks report a failure below 8 GiB total physical memory. Otherwise they warn if total physical memory is below 16 GiB or available memory is below 2 GiB. These thresholds do not predict whether a particular model will fit.

## Check the NPU driver

1. Open **Device Manager**.
2. Expand **Neural processors** or **System devices** and look for a Qualcomm Hexagon entry.
3. If you see a warning mark, inspect **Properties → Device status**. Check Windows Update and your PC manufacturer's driver updates for this specific model.

After setup, run the installed `Doctor.ps1` from PowerShell. Adjust `$AssistRoot` for a custom installation.

```powershell
$AssistRoot = Join-Path $env:LOCALAPPDATA 'OsaurusArm64Assist'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$AssistRoot\app\scripts\Doctor.ps1" -RootPath $AssistRoot -Json
```

## Check the signed DSP package

The NPU code must be signed and registered before it can run. The tested laptop already had the production-signed GenieX 0.7 HTP package registered. Helper setup downloads the pinned runtime for your Windows account, but that is not machine-wide provisioning.

`catalog_signature_status` reports the downloaded catalog's signature. `signed_dsp_package_registered_hint` indicates whether the driver inventory mentioned `libggml-htp.inf`. Neither field establishes that the NPU ran a request. [Verify an actual reply](support-and-troubleshooting.md#check-which-engine-answered).

If CPU mode works but Hybrid fails, check the first loader error, available memory, model compatibility and driver inventory. The optional installed `app\scripts\Install-DspPackage.ps1` validates the pinned runtime and catalog before requesting **machine-wide** registration through Windows Driver Store. It requires an elevated terminal and is separate from ordinary per-user setup. The tested laptop already had a compatible package, so that run did not test provisioning a new PC. Do not enable test signing or change Secure Boot. [Signed provisioning](support-and-troubleshooting.md#installable-software-and-machine-prerequisites-are-separate)

## Check Osaurus and the model

1. Open Osaurus from the Microsoft Store. Finish its first-run setup.
2. Open **Settings → About** and note the version. Version 1.0.4.0 was the tested build. Newer builds need their own check. [Compatibility result](osaurus-1.0.4-compatibility.md)
3. Download **Raptor 0.7 4B Q6_K** in Osaurus. Other models need their own load and correctness test.
4. Keep the model file. Setup and uninstall preserve it.

If **NPU Hybrid** is missing, check the completed Raptor download, tray readiness and `model_sync` in [Status.ps1](support-and-troubleshooting.md#start-here). Give Osaurus about a minute to refresh and reopen the picker. The default list can be empty even with a connected provider. Check [model eligibility](model-sharing.md#everyday-use) before [reconnecting the provider](provider-label.md).

## Check Python and the port

```powershell
python -I -c "import sys, sysconfig; print(sys.executable, sys.version.split()[0], sysconfig.get_platform())"
```

Look for CPython 3.11 or newer and `win-arm64`. A `win-amd64` interpreter runs under emulation and cannot load these ARM64 DLLs. If necessary, install the [Windows ARM64 build](https://www.python.org/downloads/windows/). When several interpreters are installed, pass the full path to the native `python.exe` with [`--python` for the installer](releases.md) or `-PythonPath` for the source script.

Check for programs listening on the default port.

```powershell
Get-NetTCPConnection -State Listen -LocalPort 8082 -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess
```

An existing listener may be this helper. Compare `OwningProcess` with the `pid` in `Status.ps1 -Json`. If another application owns the port, leave it running. Pick an unused port between 1024 and 65535. No output means the query found no listener at that moment.

For a fresh source installation with a port conflict, run [source setup](../README.md#install-from-a-source-checkout) with `-NoAutoStart` and omit `-ConnectOsaurus`. Set `port` in the installed `config.json` before connecting. The [provider instructions](provider-label.md#change-the-helper-port) also cover changing an existing connection.

## Check the context you plan to use

Auto uses 8K for Raptor Hybrid. 16K is an explicit choice, and the 16K test left little free RAM on the tested laptop. Larger contexts need more memory. [Context results](long-context.md) · [Idle unload and memory guard](automatic-lifecycle.md)

## When everything passes

After [setup](../README.md#quick-start-with-existing-models), open Osaurus and select Raptor under **NPU Hybrid**. The first native reply includes model loading. [Check which engine answered](support-and-troubleshooting.md#check-which-engine-answered) before comparing speed or changing drivers.
