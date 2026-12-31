# Windows ARM64 installer releases

Download the `*-win-arm64.exe` installer and the matching `.exe.sha256` file from the same [GitHub release](https://github.com/qayshp/osaurus-arm64-assist/releases). Check the [prerequisites](../README.md#prerequisites) first. Setup installs the helper for your Windows account and can start Osaurus to register **NPU Hybrid**.

The project's GitHub Actions installers are unsigned. Windows may show a SmartScreen warning. Check the [build and release status](status.md), confirm the download source and verify the checksum **before** running setup. Keep the original filenames together in one folder. Open PowerShell there and enter the installer filename when prompted.

```powershell
$Installer = Get-Item -LiteralPath (Read-Host 'Installer filename') -ErrorAction Stop
$Checksum = Get-Content -Raw -LiteralPath ($Installer.FullName + '.sha256') -ErrorAction Stop
$Digest, $Name = $Checksum.Trim() -split '\s+', 2
$Actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $Installer.FullName -ErrorAction Stop).Hash
if ($Name -cne $Installer.Name -or $Digest -ne $Actual) {
    throw 'The filename or SHA-256 differs. Do not run this installer.'
} else {
    'Filename and SHA-256 match.'
}
```

A match confirms that the file agrees with the checksum from that release. It cannot independently establish publisher identity. If you trust the source and the check passed, run the installer and press **Enter** at the prompt. Setup downloads the pinned Qualcomm runtime and Python dependencies. When it finishes, open Osaurus and select Raptor Q6_K under **NPU Hybrid**.

| Goal | Setup option |
|---|---|
| Connect a fresh default installation | Run the executable without arguments. It uses `%LOCALAPPDATA%\OsaurusArm64Assist`. |
| Select native ARM64 Python | Pass `--python` and the full path to `python.exe`. The source script uses `-PythonPath`. |
| Install into a new custom directory | Use the [source installer](../README.md#install-from-a-source-checkout) with `-RootPath` and `-ConnectOsaurus`. Choose a dedicated empty directory outside the source checkout. |
| Update an existing installation | Pass `--root` and the path to the owned installation. This preserves a deliberately disconnected installation. Running setup without `--root` requests a connection at the default location. |
| Check the packaged files only | Run `& $Installer.FullName --verify-payload` after verifying the download. It does not install the helper or run a model. |

## Update from the tray

The published release channel is the default. On 0.1.9 or later, the tray menu shows the installed helper version above **Check for updates**. The helper checks GitHub when its tray watcher starts and about once a day while it runs. To check now, right-click **NPU Hybrid** in the Windows notification area and choose **Check for updates**. The icon may be under the **^** arrow. When an eligible update is available, the menu shows **Install update** with its version.

Choose **Install update** to download and verify the executable and checksum. Windows opens setup so you can confirm when to install. Setup uses your existing helper folder, including a custom folder. To retry after closing setup, choose **Check for updates** again.

**No newer release found** means no eligible release appeared on the first page checked (up to 20 entries). The updater accepts published `vX.Y.Z` and `vX.Y.Z-alpha.N` tags with a strictly higher numeric package version. Both files need their exact release names and GitHub SHA-256 digests. A later alpha of the same numeric version or a successful workflow alone does not trigger a release update. If the tray reports a failed check or download, retry when GitHub is reachable.

The helper uses its own GitHub Releases updater. [Why it uses this updater, and when WinSparkle or Velopack would fit](updater-decision.md).

## Preview updates from main

Opting into previews allows the watcher to **install updates automatically** when idle. It follows successful pushes to `main` in `qayshp/osaurus-arm64-assist`, using the Windows ARM64 artifact from [Source and evidence checks](https://github.com/qayshp/osaurus-arm64-assist/actions/workflows/checks.yml). A new run can update the same numeric package version. Forks and manually dispatched builds do not supply this channel.

1. On the Windows account that runs the helper, install the [GitHub CLI](https://cli.github.com/) and sign in with `gh auth login --hostname github.com`. Check `gh auth status --hostname github.com`. The watcher needs `gh.exe` on its own PATH and a stored sign-in. The downloader removes `GH_TOKEN` and `GITHUB_TOKEN` from its environment. Restart the watcher if you just installed the CLI.
2. If your current helper has no preview option, download and extract the `osaurus-arm64-assist-windows-arm64` artifact from the newest successful push to `main`. Verify its installer and checksum as above. Run that installer once with `--root` and your existing installation path.
3. Right-click **NPU Hybrid** and select **Advanced → Follow main previews**. Clearing the checkmark returns to published release checks and leaves the installed build in place.

The watcher checks at startup and about every two minutes. **Check for updates** requests an immediate check and can retry a failed build. The watcher verifies the workflow run, commit, artifact digest, installer checksum and ARM64 executable. Setup defers while a request is active or a manually managed server is running. Changes to `requirements.lock` or `runtime.lock.json` require an interactive upgrade. For setup failures, inspect `logs\preview-setup.log` under the installation root.

Check the package version in the installed environment even with the watcher stopped. Adjust `$AssistRoot` for a custom installation. The public 0.1.9 installer supports both checks below.

```powershell
$AssistRoot = Join-Path $env:LOCALAPPDATA 'OsaurusArm64Assist'
$AssistPython = Join-Path $AssistRoot '.venv\Scripts\python.exe'
$AssistConfig = Join-Path $AssistRoot 'config.json'
& $AssistPython -I -m osaurus_arm64_assist --version
```

On **preview-capable builds only**, use the same variables to check the channel and installed build identity.

```powershell
& $AssistPython -I -m osaurus_arm64_assist preview --config $AssistConfig status
```

Replace `status` with `enable` or `disable` to change the channel. `update_channel` reports the preference for this installation. `preview_run_number` and `preview_commit` come from the installed `app\preview-build.json` manifest and can be present on either channel. They are null without a manifest. The [installed status script](automatic-lifecycle.md#status-and-troubleshooting) reports these fields only when it can verify the running watcher.

## Read updater diagnostics

On builds containing [#27](https://github.com/qayshp/osaurus-arm64-assist/issues/27), check `logs\supervisor.log` under the installation root. Each new updater entry records UTC time, update channel, operation and result. `build` identifies the installed preview when known. `target` identifies a preview being staged or installed. A release-only installation may have no build number. The watcher records its first successful check and recovery. Repeated `current` preview checks stay quiet.

For GitHub API errors, `primary rate limit exhausted` means the remaining quota was zero. A secondary limit requires an explicit GitHub error message. A bare HTTP 403 leaves the cause unknown. HTTP 429 alone cannot identify which limit applied. `retry_after` is a delay in seconds and `reset` is a UTC quota reset time. Before manually retrying a rate-limited check, follow [GitHub's guidance](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api#exceeding-the-rate-limit). The diagnostics do not change the polling schedule.

The watcher reads at most 4 KiB of an API error body for classification. It omits response text, raw headers, download URLs and local exception messages. This applies to updater entries only. Keep logs private, including the separate installer output in `logs\preview-setup.log`. Share only the relevant reviewed entries.

## Build a draft release

1. Increase the package version in both `pyproject.toml` and `src/osaurus_arm64_assist/__init__.py` and push to `main`. Packaging checks that these versions match. The updater compares the numeric package version, so changing only the alpha suffix on a tag does not offer an update. When the Python and PowerShell checks pass, GitHub Actions builds and verifies the installer for that commit.
2. Download the `osaurus-arm64-assist-windows-arm64` artifact from the matching run of **Source and evidence checks**. It contains the installer and SHA-256 checksum. To build a specific branch or tag on demand, run **Build Windows ARM64 installer**. [Automatic checks](https://github.com/qayshp/osaurus-arm64-assist/actions/workflows/checks.yml) · [Manual build](https://github.com/qayshp/osaurus-arm64-assist/actions/workflows/installer.yml)
3. Verify the workflow run's commit and compare the downloaded executable's hash with its checksum file. Attach both files to a GitHub draft release targeting that exact commit. Use the newest section in [CHANGELOG.md](../CHANGELOG.md) as the release notes, and a tag such as `v0.1.9-alpha.1` where the numeric version matches the package. Keep the filenames generated by the build.
4. Before publishing, run an isolated install or upgrade check on Windows ARM64. After publishing, verify both assets download without signing in and the updater offers the release to a lower package version.

For an isolated upgrade check, use a disposable helper folder with its own port. Confirm that the command updates that folder and keeps its existing Osaurus connection choice. Installing into an intentionally disconnected test folder should leave it disconnected.

The automated `main` build embeds `preview-build.json` in the installer and includes it alongside the executable and checksum in the Actions artifact. A manual workflow run omits the manifest. Both workflows run `--verify-payload` on Windows ARM64 and generate the `.exe.sha256` file. Neither publishes a release.

To build locally on Windows, use Git, PowerShell 7.4 or newer and the [.NET SDK pinned for packaging](../packaging/global.json). Run this from the repository root. Packaging reads the working copies of tracked files, so review `git status` first.

```powershell
.\packaging\Build-Installer.ps1 -OutputDirectory (Join-Path $PWD 'dist/release')
```

This command creates an unsigned executable in `dist/release`. It does not generate a checksum file or a preview manifest.

### Sign a build

Signing is optional. Starting with 0.1.10, the build validates the preview identity (if supplied) and the ARM64 executable before opening the signing certificate. It [signs the staged executable](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.security/set-authenticodesignature) once with SHA-256. [SignTool](https://learn.microsoft.com/en-us/windows/win32/seccrypto/signtool) adds an RFC 3161 timestamp from DigiCert using SHA-256. Install the Windows SDK or make `signtool.exe` available on PATH. The build copies the result to the output directory only after verifying the signature, signer and timestamp.

Pass the thumbprint of a certificate that is installed with its private key:

```powershell
.\packaging\Build-Installer.ps1 -CertificateThumbprint '0123456789ABCDEF0123456789ABCDEF01234567'
```

Or pass a PFX file with the password in `OSAURUS_ASSIST_PFX_PASSWORD`. The script temporarily hides this variable from Git, .NET and SignTool subprocesses. It loads the PFX directly and disposes the certificate handle even on failure. It never imports or deletes a certificate in the personal store, including when the same thumbprint is already installed.

```powershell
try {
    $env:OSAURUS_ASSIST_PFX_PASSWORD = Read-Host 'PFX password' -MaskInput
    .\packaging\Build-Installer.ps1 -PfxPath 'C:\keys\assist.pfx'
} finally {
    Remove-Item Env:OSAURUS_ASSIST_PFX_PASSWORD -ErrorAction SilentlyContinue
}
```

Use exactly one option when signing. Keep passwords out of scripts and command lines. The timestamp service needs network access.

Run `pwsh -NoProfile -File .\packaging\Test-InstallerSigning.ps1` to exercise validation, failures and cleanup with simulated certificates. This offline check cannot establish that a real signing key, trust chain or timestamp service works.

Check a signature by hand:

```powershell
Get-AuthenticodeSignature -LiteralPath '.\dist\OsaurusArm64Assist-0.1.9-win-arm64.exe' | Format-List Status, SignerCertificate
```

For a signed build, use the actual output filename. Confirm `Status` is `Valid` and the signer is the expected certificate. Compute any published checksum from the final signed file. A valid signature does not guarantee that Windows will suppress a SmartScreen warning.

The runner's payload check covers the executable and bundled setup files. Physical Hexagon inference needs a separate test on Snapdragon hardware. See the [benchmark record](benchmarks.md) for hardware results.
