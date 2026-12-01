# Automatic lifecycle with Osaurus

Companion 0.1.2 enables automatic startup and shutdown with Osaurus by default. After installation and provider setup, open Osaurus normally and select a companion profile. The watcher starts the companion server, waits for readiness, and refreshes Osaurus's provider discovery. Model weights and CPU/GPU/NPU contexts load when an inference request selects a profile.

Your existing Osaurus shortcuts and the app's own launch-at-login preference remain in place. This feature adds its own per-user Windows Startup shortcut for a hidden `pythonw` watcher. It does not require administrator access.

## App lifetime, tray behavior and model lifetime

| Situation | Companion behavior |
|---|---|
| Sign in to Windows while Osaurus is closed | The small watcher waits for the app |
| Open the official Store Osaurus app in the same user session | The watcher starts the companion server and refreshes provider discovery when ready |
| Minimize Osaurus or close its window to the system tray | The app and companion remain available |
| Stop using a loaded model | The companion applies the [idle interval selected in Osaurus](idle-policy.md) |
| Actually quit Osaurus | After a short confirmation delay, the watcher stops the companion server and model workers |
| Open Osaurus again in the same sign-in session | The waiting watcher starts the companion again |

The watcher follows the verified `Osaurus.App.exe` from the official Store package in the same Windows user session. The presence of a similarly named process elsewhere or the visibility of a window is insufficient. This lets tray operation continue while distinguishing it from a true app exit.

The watcher remains running while waiting for the next launch. It has a memory cost, and a ready server has its own overhead. Neither state alone allocates the large model weights or NPU contexts used for inference. Resource and startup timings must be measured on the actual machine; the earlier model benchmarks do not measure this new watcher.

Keep Osaurus running while using the companion through another client. A true Osaurus exit also ends the companion's active service lifetime. Manual companion stop and uninstall likewise stop its model workers.

## What setup adds

The normal installer enables one owned shortcut in the current user's Windows Startup folder. It is associated with the companion installation's GUID, so disabling or uninstalling this feature can target that shortcut while preserving unrelated startup items. Windows starts the hidden watcher at sign-in. Setup also starts the watcher for the current session.

The shortcut belongs to the companion. It does not replace an Osaurus shortcut or enable Osaurus itself at sign-in. If you already enable Osaurus's own startup preference, the watcher follows that app launch; otherwise it waits until you open Osaurus yourself.

Updates respect an entry disabled in **Windows Settings → Apps → Startup** or Task Manager's **Startup apps** tab; the installer does not force it to resume. Re-enable it there when that Windows-level choice should change.

The current source installer also adds **Osaurus ARM64 Assist** to Start. Opening it starts the watcher for this session, even if you turned off the sign-in shortcut in Windows. If you installed in manual-only mode, it starts the server directly for this session. A custom installation directory gets its own entry with the installation ID appended.

The watcher starts the main companion server only for the verified app lifetime. The server retains its existing on-demand model loading and one-worker execution policy. Managed startup refreshes Osaurus's model discovery after the listener is ready, so normal use does not require a separate model-list refresh step.

## Tray status and Advanced models

Hover over **NPU Hybrid** in the Windows notification area. Look under the `^` arrow if Windows put it in overflow.

An intact egg means the helper is waiting, starting, or stopping. A hatchling means it is ready, and a warning triangle means it needs attention. The tooltip gives the more specific status, including whether a model is loaded.

| Status | Meaning |
|---|---|
| Waiting for Osaurus | The watcher is running and will start the server when you open Osaurus |
| Starting | The watcher is starting the server |
| Ready | The watcher verified the local server. Your first request loads the model |
| Ready — model loaded | A native companion model has finished loading |
| Stopping | The watcher is shutting down the helper after a tray quit |
| Needs attention | The watcher reports a startup, shutdown or app-detection problem. Run the status script below for details |

Right-click the icon and choose **Advanced → Show experimental models** to see the other profiles in Osaurus. The watcher saves that preference for the next sign-in and requests a catalog refresh. Osaurus can cache the picker for about a minute. Reopen the picker after a refresh if its list still shows the old entries. The control changes discovery only. Saved provider-qualified model IDs remain usable, and model settings still come from Osaurus.

Right-click the icon and choose **Quit Helper** to stop the watcher and its managed server and model workers. The helper requests a graceful shutdown first. If it cannot complete the stop, the icon reports **Needs attention** and you can choose **Quit Helper** again. Osaurus stays open and the Startup shortcut and settings are preserved. To resume in the same session, open **Osaurus ARM64 Assist** from Start. Older installers have a sign-in shortcut you can open with `shell:startup`. An enabled Startup shortcut starts the watcher again at the next Windows sign-in.

On quit, the helper withdraws its model list and asks Osaurus to refresh before the companion listener stops. Startup restores the list and retries discovery while Osaurus catches up. The existing provider and its model IDs are kept for saved chats and agents.

A forced termination can leave the picker showing its cached list until Osaurus refreshes. Osaurus for Windows 1.0.5 can also pause retries for about 30 seconds after an unsuccessful provider lookup. The desktop picker has a separate cache. Reopen it after the cache expires to refresh its entries.

## Disable automatic management

For the default installation, run this from the source checkout:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Disable-AutoStart.ps1
```

For a custom installation, add `-RootPath <installation-directory>`. The helper removes only the owned startup entry, records the disabled preference, and stops the watcher and the server it manages. An untracked manually started server is preserved. This is the persistent opt-out. A disabled `auto_start: false` value is retained by companion configuration backup and restore.

For an advanced manual installation, opt out during setup:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Install.ps1 -NoAutoStart
```

The manual `Start.ps1` and `Stop.ps1` commands remain available. `Start.ps1` starts only a manual server. `Stop.ps1` stops the watcher first, followed by the owned server and model workers, while leaving the login shortcut available for future sign-ins. Use `Disable-AutoStart.ps1` when the automatic login behavior should also remain disabled.

To enable management again for the current sign-in session, use:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Enable-AutoStart.ps1
```

The first enable can restart an existing owned companion server to transfer its lifetime to the watcher. Repeating enable with a healthy watcher is idempotent. The owned login entry supports later sign-ins according to your Windows Startup Apps choice. Normal daily use needs neither helper command: open or quit Osaurus normally.

## Status and troubleshooting

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Status.ps1 -Json
```

Inspect startup, watcher and tray registration, server and model readiness, and idle policy. The companion's local logs provide startup and shutdown details. Tray registration can be healthy when Windows puts the icon in overflow.

If the server does not follow the app, check that the official Store app is running in the same Windows user session and that automatic management is enabled. A deliberate manual stop ends the current watcher; a future sign-in can start it again through the retained login shortcut. Diagnose stale identities or blocked startup from the helper's state/logs instead of stopping every Python process.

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
