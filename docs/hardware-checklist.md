# Hardware and software checklist

Use this list before you install the helper. Each item is a real dependency. A missing item stops the model from loading, or makes a slow and unstable run.

The tested machine was one Surface Laptop 7 with a Snapdragon X Plus, Hexagon v73, 16 GB of RAM and Windows 11 ARM64. Other Snapdragon X models are plausible, but they are not tested. Intel and AMD NPUs are not supported. [Support limits](support-and-troubleshooting.md)

| Item | Why it matters | If it fails |
|---|---|---|
| Windows 11 ARM64 | The pinned runtime contains ARM64 DLLs and an ARM64 host stub | Stop. An x64 Windows PC cannot load them |
| Snapdragon X CPU and Hexagon NPU | The NPU payload targets Qualcomm Hexagon | Use CPU mode, or a different PC |
| 16 GB of RAM or more | The handoff keeps two model contexts in RAM | Use a smaller model or a smaller context |
| Enough free disk | The GGUF, the runtime and the Python environment take space | Free space before you start |
| A current NPU driver | The driver carries the Hexagon firmware interface | Install Windows and OEM updates |
| A trusted signed DSP package | The NPU code must be signed to run | Ask your OEM, or use CPU mode |
| Osaurus for Windows from the Store | The helper registers a provider in it | Install it and finish its setup |
| Raptor 0.7 4B Q6_K, or another tested model | Only tested model and quantizer pairs are supported | Download Raptor, or use CPU mode |
| Native ARM64 Python 3.11 or newer | The server and the installer run on it | Install the ARM64 build from python.org |
| A free local port | The companion serves on `127.0.0.1:8082` by default | Change `port` in the configuration |
| GitHub access | Setup downloads the pinned runtime, and updates check GitHub | Use a network that allows GitHub |

## Check Windows and the processor

Open **Settings → System → About**.

1. Read **System type**. It must say **64-bit operating system, ARM-based processor**.
2. Read **Processor**. It must name a Snapdragon X chip.
3. Read **Installed RAM**. 16 GB is the tested size. Less memory is not covered by the evidence.

If **System type** says x64, this PC cannot run the native helper. Do not install it.

## Check memory and disk

1. Open **Task Manager → Performance → Memory**. Look at **Available**. A large model needs several GB free before it loads.
2. Open **Settings → System → Storage**. Keep space for the model file, the pinned runtime and the Python environment.

The Hybrid profile peaked at 10.37 GiB of full working set on the tested laptop. That left about 12 MiB of free physical memory for a moment. Close other apps before the first load. [Memory measurements](methodology.md#memory-measurements)

## Check the NPU driver

1. Open **Device Manager**.
2. Expand **Neural processors** or **System devices** and look for a Qualcomm Hexagon entry.
3. A warning mark means the driver is missing or stopped. Install Windows Update and the OEM driver package for your PC model.

After setup, the installed `Doctor.ps1` script reports runtime integrity and signed DSP registration. Run it from the installation folder:

```powershell
$AssistRoot = Join-Path $env:LOCALAPPDATA 'OsaurusArm64Assist'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$AssistRoot\app\scripts\Doctor.ps1" -RootPath $AssistRoot -Json
```

## Check the signed DSP package

The NPU code must be signed and registered before it can run. The tested laptop already had the production-signed GenieX 0.7 HTP package registered. Helper setup downloads the pinned runtime for your Windows account, but that is not machine-wide provisioning.

A working model reply on the NPU is the only proof. A listed device, a valid signature or a running server is not proof. [Signed provisioning](support-and-troubleshooting.md#installable-software-and-machine-prerequisites-are-separate)

If the reply fails while CPU mode works, the DSP package or the driver is the likely cause. Do not enable test signing or change Secure Boot.

## Check Osaurus and the model

1. Open Osaurus from the Microsoft Store. Finish its first-run setup.
2. Open **Settings → About** and note the version. Version 1.0.4.0 was the tested build. Newer builds need their own check. [Compatibility result](osaurus-1.0.4-compatibility.md)
3. Download **Raptor 0.7 4B Q6_K** in Osaurus. Other models need their own load and correctness test.
4. Keep the model file. Setup and uninstall preserve it.

If **NPU Hybrid** does not appear in the model picker, the provider is not connected. Reconnect it with the installed `Connect-Osaurus.ps1` script. [Provider labels](provider-label.md)

## Check Python and the port

```powershell
python -c "import platform; print(platform.machine())"
```

The answer must be `ARM64`. An `AMD64` answer means an x64 Python, which cannot load the ARM64 DLLs. Install the ARM64 build from [python.org](https://www.python.org/downloads/windows/).

Check the port if another program already uses it:

```powershell
Get-NetTCPConnection -LocalPort 8082 -ErrorAction SilentlyContinue
```

No output means the port is free. If it is used, set another `port` in the configuration.

## Check the context you plan to use

Auto uses 8K for Raptor Hybrid. 16K is an explicit choice, and the 16K test left little free RAM on the tested laptop. Larger contexts need more memory. [Context results](long-context.md) · [Idle unload and memory guard](automatic-lifecycle.md)

## When everything passes

Install the helper, open Osaurus, and select Raptor under **NPU Hybrid**. The first reply loads the model and is slower than later replies. If the reply is slow or fails, read [troubleshooting](support-and-troubleshooting.md) and [releases](releases.md) before you change drivers or settings.
