# Automatic lifecycle with Osaurus

After setup, open Osaurus as usual. A small watcher waits for the Store app and starts the helper's local server when Osaurus opens. It refreshes the model list so you can select **NPU Hybrid**. The first request loads the model.

| When you… | What the helper does |
|---|---|
| Sign in to Windows with Osaurus closed | Waits for you to open Osaurus |
| Minimize Osaurus or close its window to the tray | Stays available |
| Leave a model idle | Unloads it at the [interval selected in Osaurus](idle-policy.md) |
| Quit Osaurus from its tray menu | Stops the server and model workers after a short delay, then waits for the next launch |

The watcher follows the Microsoft Store Osaurus app in your Windows session. If you use the helper from another client, keep Osaurus running. The waiting watcher and the running server use some RAM. The model and its inference buffers load on demand.

## What setup adds

Setup starts the watcher and adds its own entry in the current user's Windows Startup folder. You can turn that entry off in **Settings → Apps → Startup** or Task Manager's **Startup apps** tab. Setup preserves your choice on upgrades. Osaurus keeps its own sign-in preference.

Starting with 0.1.7, setup also creates an **Osaurus ARM64 Assist** entry in **Start** and **Settings → Apps → Installed apps**. Custom installations append the installation ID to the Windows entries. The Start entry uses the same egg icon as the tray.

## Tray status and Advanced models

Hover over **NPU Hybrid** in the Windows notification area. Look under the `^` overflow arrow if needed. The egg shows that the helper is waiting, starting or stopping. The hatchling shows that the server is ready. The triangle shows that the helper needs attention.

| Tooltip | Meaning |
|---|---|
| Waiting for Osaurus | Open Osaurus to start the companion server |
| Starting | The server is starting |
| Ready | The local server is responding. Your first request loads the model |
| Ready — model loaded | A companion model is loaded |
| Stopping | The helper is shutting down |
| Needs attention | Check the [status output and logs](#status-and-troubleshooting) |

Choose **Advanced → Show experimental models** in the tray menu to see more profiles. That preference affects the model list. Saved chats and agents retain their model IDs.

The following controls are in 0.1.8 and later. Check [your build](status.md#establish-your-starting-point) if some are missing.

The tray menu names the model the helper currently has loaded. After idle unload it shows **no model loaded**. Models loaded by Osaurus itself appear in the Osaurus tray menu.

The menu also shows **Model memory** for the helper's model process and **Free RAM**. Choose **Unload model** to release the model now. While a reply runs, the menu shows **Busy — a reply is running**.

If free RAM falls below `memory_floor_mib`, the menu shows **Low memory — free …** and the tooltip adds **· low memory**. This warning uses free physical RAM. The load and guard checks still use system commit.

Starting in 0.1.10, reopen the menu after choosing **Unload model** to see **Model unloaded**, **Unload skipped — model was busy**, or **Unload failed — see the helper log**. A busy result leaves the model loaded. Wait for the reply to finish and try again. The notice clears on another attempt or a change of model, worker or helper state. In 0.1.8 and 0.1.9 the notice can be missing.

**Last reply** shows the engine used, model load time and any fallback reason. It can remain visible after unload. When the helper delegates a request, Osaurus handles its own loading and the load time is unavailable. [Check which engine answered](support-and-troubleshooting.md#check-which-engine-answered).

On 0.1.9 or later, the tray menu shows the installed helper version above **Check for updates**. Starting in 0.1.10, the same row includes the installed build number when the installer supplied a build manifest. Switching update channels does not change this number.

The tray follows published releases by default. **Advanced → Follow main previews** opts this Windows installation into checked builds from GitHub Actions. [Preview setup and update timing](releases.md#preview-updates-from-main)

If the desired model is missing, make sure its download has finished and reopen the picker. Osaurus can show an older list for about a minute. Osaurus for Windows 1.0.5 also paused provider retries for about 30 seconds after some lookup failures, including after a forced helper stop. The helper retries discovery while Osaurus catches up.

## Stop and resume the helper

Right-click the tray icon and choose **Quit Helper** to stop the watcher, server and model workers while leaving Osaurus open. The helper asks Osaurus to refresh its list before shutting down. On the next launch, it restores discovery with the same provider and model IDs. If the tooltip shows **Needs attention** after a quit request, check the status or try **Quit Helper** again.

- On 0.1.7 or later, open **Osaurus ARM64 Assist** in Start. It starts the helper for this session regardless of your Windows sign-in setting. A manual-only installation starts the server directly.
- On 0.1.6, press **Win+R**, enter `shell:startup`, and open the **Osaurus ARM64 Assist** shortcut. Windows also launches the watcher at the next sign-in if its Startup entry is enabled.

## Disable automatic management

To turn off the watcher and remove its sign-in entry, run the installed script below. Use the appropriate installation directory for `$AssistRoot`. An independently started server stays available.

```powershell
$AssistRoot = Join-Path $env:LOCALAPPDATA 'OsaurusArm64Assist'
$AssistScripts = Join-Path $AssistRoot 'app\scripts'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $AssistScripts 'Disable-AutoStart.ps1') -RootPath $AssistRoot
```

To restore automatic management, run `Enable-AutoStart.ps1` from the same installed scripts folder with the same `-RootPath`. The first enable can restart an existing owned server so the watcher can manage it. The source installer also accepts `-NoAutoStart` for manual setup. A configuration backup retains that choice.

For manual control, `Start.ps1` launches the companion server. `Stop.ps1` stops its watcher, server and workers while keeping the sign-in shortcut.

## Status and troubleshooting

Use the installed status script, including on a machine where you downloaded the installer without cloning the repository.

```powershell
$AssistRoot = Join-Path $env:LOCALAPPDATA 'OsaurusArm64Assist'
$AssistScripts = Join-Path $AssistRoot 'app\scripts'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $AssistScripts 'Status.ps1') -RootPath $AssistRoot -Json
```

Status shows the watcher, tray, server, model, and idle policy. `update_status` and `update_version` show the watcher's latest update state and any offered version. Preview-capable builds also report `update_channel`, `preview_run_number`, and `preview_commit`. The `logs` folder under your installation contains startup and shutdown details. If the server does not follow the app, check that the Store app is running in the same Windows session and that automatic management is enabled. [Installation and model support](support-and-troubleshooting.md)

## Live verification on the test laptop

The November 15, 2026 checks exercised companion **0.1.2** with Windows Osaurus **1.0.3** on the documented Snapdragon Surface laptop. A real Qwen3-0.6B CPU model worker was loaded and observed before the quit test. The [sanitized lifecycle receipt](../evidence/automatic-lifecycle-live.json) records these observations separately from the earlier inference benchmarks.

| Check | Observation |
|---|---|
| Normal Osaurus quit through its own CLI | The managed companion server and the observed native model worker both stopped |
| Quit-and-process-cleanup cycle | **8.656 seconds** in the measured cycle |
| Watcher after the app quit | Remained running and waiting for the next app launch |
| Waiting watcher memory | Two associated `pythonw` processes had **31.93 MiB summed full working set** and **14.55 MiB summed private committed bytes** |
| Activation of the exact registered Startup shortcut in the current session | Started the waiting watcher while Osaurus was closed; the main companion server stayed off |
| Osaurus launch using its own CLI | Automatically started the managed server; **seven profiles** were discovered without manual refresh, and no model was preloaded |
| Disable automatic management | Removed the owned hook and stopped the managed server while Osaurus stayed running |
| Enable → owned, healthy managed server | **3.253 seconds** in the measured cycle |
| Repeat enable with the healthy watcher | Preserved the same server instance |
| Preservation checks | Other Startup-folder entry hashes and the full Osaurus configuration export were unchanged; seven companion profiles remained available |

The shutdown measurement includes the normal app quit and process-cleanup observation; it is not just the confirmation-delay setting or a promised shutdown deadline. The enable measurement covers the helper operation through owned-server readiness. These are observed cycles, rather than startup or shutdown guarantees. Application launch/quit used the Osaurus CLI. The registered companion shortcut was separately activated in the existing signed-in session; this does not establish a normal Osaurus desktop-shortcut launch, a reboot or a fresh Windows sign-in. No forced OS shutdown was used.

The two memory figures describe different views and must not be added together. Summed working sets can count shared pages more than once, while private bytes describe committed memory. These values measure the waiting helper, with the model worker and main server stopped. See [memory measurement boundaries](methodology.md#memory-measurements) for the distinction from loaded-model memory.

## Why a Windows watcher

The checked [Windows CLI/import interface](https://docs.osaurus.ai/windows/cli#osaurus-import) does not provide a documented executable lifecycle hook for an arbitrary OpenAI-compatible provider. Arbitrary bundle runtimes/executables are refused, and `serve --supervise` is Mac-only. MCP stdio starts MCP tool servers, which is a different protocol contract.

Microsoft documents the [current-user Startup folder](https://support.microsoft.com/en-us/windows/experience/startup-boot/configure-startup-applications-in-windows) as a supported way to start an application at sign-in. The companion uses that separate owned entry to preserve the user's existing app launch choices.

Osaurus documents that [Windows automation continues while the app is in the system tray](https://docs.osaurus.ai/windows/automation#when-they-run), and that [`osaurus stop` quits the Windows app](https://docs.osaurus.ai/windows/cli#osaurus-stop). The watcher therefore follows actual process lifetime. The prior 0.1.0 acceptance receipts and 0.1.1 idle-policy evidence retain their original scope; they do not certify the 0.1.2 lifecycle behavior.
