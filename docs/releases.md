# Windows ARM64 installer releases

Download the `*-win-arm64.exe` installer and the matching `.exe.sha256` file from the same [GitHub release](https://github.com/qayshp/osaurus-arm64-assist/releases). Check the [prerequisites](../README.md#prerequisites) first. Setup installs the helper for your Windows account and can start Osaurus to register **NPU Hybrid**.

The community installer is unsigned. Windows SmartScreen may show **Windows protected your PC** when you run it. Choose **More info**, then **Run anyway**. To verify the download, open PowerShell in the downloads folder, enter the name or path of the actual installer, and compare the **Hash** with the value in the downloaded `.sha256` file.

```powershell
$InstallerPath = Read-Host 'Path to the downloaded installer'
Get-FileHash -Algorithm SHA256 -LiteralPath $InstallerPath
```

If the hashes match, run the installer and press **Enter** in its setup window. Setup downloads the pinned Qualcomm runtime and Python dependencies. When it finishes, open Osaurus and select Raptor Q6_K under **NPU Hybrid**.

## Update from the tray

The published release channel is the default. The helper checks GitHub when its tray watcher starts and about once a day while it runs. To check now, right-click **NPU Hybrid** in the Windows notification area and choose **Check for updates**. The icon may be under the **^** arrow. When an eligible update is available, the menu shows **Install update** with its version.

Choose **Install update** to download and verify the executable and checksum. Windows opens setup so you can confirm when to install. Setup uses your existing helper folder, including a custom folder. To retry after closing setup, choose **Check for updates** again.

On this channel, **No newer release found** means the helper found no newer published installer with both required assets. A successful push to `main` makes its installer available through the preview channel below. If the tray reports a failed check or download, try again when GitHub is reachable.

## Preview updates from main

Preview builds are unsigned like the other builds, and they are not published releases.

Preview is an opt-in channel for following successful `main` builds on a test laptop. It uses the Windows ARM64 artifact from [Source and evidence checks](https://github.com/qayshp/osaurus-arm64-assist/actions/workflows/checks.yml). Public installers continue to come from [GitHub Releases](https://github.com/qayshp/osaurus-arm64-assist/releases).

1. On the Windows account that runs the helper, install the [GitHub CLI](https://cli.github.com/) and sign in with `gh auth login`. Use `gh auth status` to confirm the CLI is signed in.
2. If your current helper has no preview option, download the `osaurus-arm64-assist-windows-arm64` artifact from the newest successful push to `main`. Verify and run its installer once in your existing installation folder. See the checksum instructions above. For a custom folder, pass `--root <installation-path>` to setup.
3. Right-click **NPU Hybrid** and select **Advanced → Follow main previews**. Clear the checkmark to return to published release checks.

The watcher checks when it starts and about every two minutes while running. **Check for updates** checks the selected channel immediately. For a qualifying build, the watcher verifies the workflow run, commit, artifact digest, installer checksum, and ARM64 executable before launching setup. It waits for helper inference to become idle before installing a preview automatically. If a preview changes the pinned Python dependencies or Qualcomm runtime, finish that update in interactive setup.

To manage the same preference from PowerShell, use the installed helper's Python environment:

```powershell
$AssistRoot = Join-Path $env:LOCALAPPDATA 'OsaurusArm64Assist'
$AssistPython = Join-Path $AssistRoot '.venv\Scripts\python.exe'
$AssistConfig = Join-Path $AssistRoot 'config.json'
& $AssistPython -I -m osaurus_arm64_assist preview --config $AssistConfig status
```

Replace `status` with `enable` or `disable` to change the channel. Use your actual installation folder for `$AssistRoot`. The [installed status script](automatic-lifecycle.md#status-and-troubleshooting) reports the update channel and preview run number and commit.

## Build a draft release

1. Increase the package version in both `pyproject.toml` and `src/osaurus_arm64_assist/__init__.py` and push to `main`. Packaging checks that these versions match. The updater compares the numeric package version, so changing only the alpha suffix on a tag does not offer an update. When the Python and PowerShell checks pass, GitHub Actions builds and verifies the installer for that commit.
2. Download the `osaurus-arm64-assist-windows-arm64` artifact from the matching run of **Source and evidence checks**. It contains the installer and SHA-256 checksum. To build a specific branch or tag on demand, run **Build Windows ARM64 installer**. [Automatic checks](https://github.com/qayshp/osaurus-arm64-assist/actions/workflows/checks.yml) · [Manual build](https://github.com/qayshp/osaurus-arm64-assist/actions/workflows/installer.yml)
3. Verify the workflow run's commit and compare the downloaded executable's hash with its checksum file. Attach both files to a GitHub draft release targeting that exact commit. Use the newest section in [CHANGELOG.md](../CHANGELOG.md) as the release notes, and a tag such as `v0.1.8-alpha.1` where the numeric version matches the package. Keep the filenames generated by the build.
4. Before publishing, run an isolated install or upgrade check on Windows ARM64. After publishing, verify both assets download without signing in and the updater offers the release to a lower package version.

For an isolated upgrade check, use a disposable helper folder with its own port. Confirm that the command updates that folder and keeps its existing Osaurus connection choice. Installing into an intentionally disconnected test folder should leave it disconnected.

Maintainers can build the same package locally with the [.NET SDK pinned for packaging](../packaging/global.json). Use PowerShell 7.4 or newer from the checkout.

```powershell
.\packaging\Build-Installer.ps1 -OutputDirectory (Join-Path $PWD 'dist/release')
```

This command makes an unsigned installer, as before.

### Sign a build

Signing is optional. Add one signing option to sign the built executable and the installer. The script uses `signtool.exe` from PATH, or from the Windows SDK under `C:\Program Files (x86)\Windows Kits\10\bin`. It stops when `signtool.exe` or the certificate is missing, or when a signature is not valid after signing.

Pass the thumbprint of a certificate that is installed with its private key:

```powershell
.\packaging\Build-Installer.ps1 -CertificateThumbprint '0123456789ABCDEF0123456789ABCDEF01234567'
```

Or pass a PFX file. Put its password in the `OSAURUS_ASSIST_PFX_PASSWORD` environment variable first. The script imports the file into `Cert:\CurrentUser\My` for the build and removes it after.

```powershell
$env:OSAURUS_ASSIST_PFX_PASSWORD = Read-Host 'PFX password'
.\packaging\Build-Installer.ps1 -PfxPath 'C:\keys\assist.pfx'
Remove-Item Env:OSAURUS_ASSIST_PFX_PASSWORD
```

Do not pass either signing option together, and do not put the PFX password in the script or on the command line. Signing uses SHA-256 and the DigiCert timestamp service, so the build needs network access.

Check a signature by hand:

```powershell
Get-AuthenticodeSignature -LiteralPath '.\dist\OsaurusArm64Assist-0.1.8-win-arm64.exe' | Format-List Status, SignerCertificate
```

`Status` must be `Valid`, and the signer must be the expected certificate. A matching SHA-256 hash does not prove who built the file. Only a valid signature does.

An unsigned build shows the SmartScreen warning above. A signature from a trusted certificate removes the warning after Windows builds reputation for the certificate. A new certificate can still show a warning at first. The current GitHub Actions workflow makes unsigned builds.

The runner's payload check covers the executable and bundled setup files. Physical Hexagon inference needs a separate test on Snapdragon hardware. See the [benchmark record](benchmarks.md) for hardware results.
