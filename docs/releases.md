# Windows ARM64 installer releases

Download the `*-win-arm64.exe` asset and its companion `.sha256` file from [GitHub Releases](https://github.com/qayshp/osaurus-arm64-assist/releases). The launcher requires native ARM64 Windows and uses the built-in Windows PowerShell. Follow the [installation prerequisites](../README.md#prerequisites) for ARM64 Python, Osaurus, and the hardware runtime. Setup uses the Osaurus CLI to start the app if needed.

The installer is unsigned. To verify the download, compare the hash in the `.sha256` file against the result of the following command, using the filename of the downloaded executable.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\OsaurusArm64Assist-0.1.6-win-arm64.exe
```

## Update from the tray

The helper checks its public GitHub releases when the watcher starts and about once a day. Right-click **NPU Hybrid** and choose **Check for updates** to check immediately. When a newer installer is available, the tooltip shows its version and the menu offers **Install update**.

Choosing **Install update** downloads the matching executable and checksum. The helper checks both files against GitHub's recorded hashes and verifies that the executable targets Windows ARM64. Windows opens the normal setup window for you to confirm the installation. Setup uses your existing helper installation directory, including a custom directory. To retry after closing setup, choose **Check for updates** again.

The update check uses published releases with a newer package version and both installer assets. Each installer update needs a new version in the two package version files, including alpha updates.

## Build a draft release

1. Update the version in `pyproject.toml` and `src/osaurus_arm64_assist/__init__.py` and push to `main`. When the Python and PowerShell checks pass, GitHub Actions builds and verifies the installer for that commit.
2. Download the `osaurus-arm64-assist-windows-arm64` artifact from the matching run of **Source and evidence checks**. It contains the installer and SHA-256 checksum. To build a specific branch or tag on demand, run **Build Windows ARM64 installer**. [Automatic checks](https://github.com/qayshp/osaurus-arm64-assist/actions/workflows/checks.yml) · [Manual build](https://github.com/qayshp/osaurus-arm64-assist/actions/workflows/installer.yml)
3. Verify the workflow run's commit and the downloaded checksum. Attach both files to a GitHub draft release targeting that exact commit. Use an alpha prerelease tag while the helper is experimental. Publish the draft after reviewing the release notes and assets.

Maintainers can build the same package locally with the [.NET SDK pinned for packaging](../packaging/global.json). Use PowerShell 7.4 or newer from the checkout.

```powershell
.\packaging\Build-Installer.ps1 -OutputDirectory (Join-Path $PWD 'dist/release')
```

The runner's payload check covers the executable and bundled setup files. Physical Hexagon inference needs a separate test on Snapdragon hardware. See the [benchmark record](benchmarks.md) for hardware results.
