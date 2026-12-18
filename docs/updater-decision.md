# Why the helper uses its own updater

**Decision, December 15, 2026.** The helper checks, verifies and stages public release updates with its own code in [`updates.py`](../src/osaurus_arm64_assist/updates.py). It reads GitHub Releases, then hands the verified installer to Windows setup. The published release channel keeps this design.

## Why it fits now

- **It matches the current installer.** Setup is a Windows ARM64 executable with an embedded payload and PowerShell scripts. It updates an existing helper folder and keeps user choices. The updater only needs to find, verify and start that file.
- **It adds no runtime dependency.** The updater uses only the Python standard library. It loads no DLL, and it works with an unsigned installer.
- **It checks the release before setup runs.** It accepts only a published tag (`vX.Y.Z` or `vX.Y.Z-alpha.N`) with a higher numeric package version. It requires the exact installer and `.sha256` asset names, GitHub SHA-256 digests, size limits, timeouts, a valid ARM64 executable header and the Internet zone mark. The user confirms in setup, so Windows SmartScreen and other reputation checks can still run.
- **It fits the tray.** The watcher checks at start and about once a day. The tray shows the update state and the **Install update** item. It needs no separate update windows.
- **The preview channel is separate.** Opt-in previews use GitHub Actions artifacts and a signed-in `gh.exe`. WinSparkle and Velopack do not cover that flow.

## When WinSparkle would be a better fit

Choose [WinSparkle](https://winsparkle.org/) if the project keeps the current installer but wants a maintained update library with its own native update dialog. WinSparkle is MIT licensed, active and ships an ARM64 DLL. It reads an XML appcast feed that the project must host over HTTPS. The Python binding `pywinsparkle` is dormant since 2019 (WinSparkle 0.6.0), so use the C API directly or a maintained binding. It replaces the tray update rows with its own dialog.

## When Velopack would be a better fit

Choose [Velopack](https://pypi.org/project/velopack/) if the project starts fresh or plans to replace the installer and install layout. Velopack is MIT licensed and active. It provides the installer, delta updates, silent background updates, a GitHub Releases source and ARM64 Python wheels. Moving now would rebuild setup, migrate existing installs and change the release process. The preview channel would still need custom code.

## Options that do not fit

- **MSIX App Installer** needs a signed MSIX package. Published builds are unsigned, so it cannot apply yet.
- **Squirrel.Windows** has no active maintenance since 2020. **PyUpdater** and **Esky** are archived or old.

## Revisit this decision when

- Published builds have a trusted signing certificate and MSIX packaging.
- The release channel needs delta downloads or silent background updates.
- The project wants to remove the custom release checks and verification code.

Check this note again if those needs change. The review of the libraries above is from December 15, 2026.
