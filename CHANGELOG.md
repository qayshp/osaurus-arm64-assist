# Changelog

Release notes for Osaurus ARM64 Assist. The package version is in `pyproject.toml`.

## 0.1.10

### What changed

- The tray keeps the result of **Unload model** visible when a reply is busy or an unload fails. A new model or a retry clears the old notice.
- **Last reply** suggests what to try for common fallbacks. The version row also shows the installed build number when available, on either update channel.
- Settings imports restore the prompt-cache preference. Older backups leave it unchanged. New installations still default to caching off and no queue wait.
- The acceptance client supports synchronized 8K Raptor profiles and checks fresh per-request evidence through Osaurus. The 2K workflow remains available.
- Optional installer signing uses the supplied certificate directly and checks the signer and timestamp. Community builds remain unsigned.
- [Updater diagnostics](docs/releases.md#read-updater-diagnostics) include UTC time, channel, operation and known build numbers. GitHub rate limits are distinguished from unexplained HTTP 403 responses.

### Verification

See the [verification record](docs/status.md) and [Windows ARM64 acceptance issue](https://github.com/qayshp/osaurus-arm64-assist/issues/22). Automated checks use simulated inference. They cannot establish physical acceleration.

## 0.1.9

### What changed

- The tray menu shows the installed helper version above the update controls. The version comes from the installed package, so it follows each release.

### Testing status

- The tray version row needs a visual check on Windows 11 ARM64.
- The tray rows, prompt cache and JSON Schema subset from 0.1.8 still need a run on Snapdragon hardware. Signing still needs a build with a real certificate. The published installer is unsigned.

### Install or update

Download the Windows ARM64 installer and the matching `.exe.sha256` file from the release. The community installer is unsigned. [Verify the checksum and check prerequisites](docs/releases.md).

If the helper is already installed, right-click **NPU Hybrid** in the notification area and choose **Check for updates**, then **Install update**.

## 0.1.8

### What changed

- The tray menu shows the loaded model, its memory and free RAM. It warns when free memory is low, shows when a reply is running, and reports the result of **Unload model**. **Unload model** releases the model without quitting the helper.
- `GET /health` reports `busy` while a reply runs. A second chat request gets HTTP 429 with `Retry-After: 1` by default. Set `queue_seconds` (0 to 60) to let it wait for the slot.
- Prompt-prefix reuse is available behind the `prompt_cache` switch. The switch is off by default. When it is on and the runtime supports it, the next request keeps the shared prefix and reports `reused_prompt_tokens`. [Check reuse on the laptop](docs/model-sharing.md#check-prompt-prefix-reuse-on-the-laptop).
- `doctor` prints a table of compatibility checks and a **Fix first** line. The checks cover Windows and Python architecture, memory, runtime hashes, model files, the helper endpoint and the DSP catalog. It exits 1 only on a hard failure. [Hardware checklist](docs/hardware-checklist.md).
- `response_format: json_schema` accepts an object root with typed properties, `required`, `enum`, `additionalProperties: false` and arrays. The helper rejects `$ref`, `oneOf`, `anyOf`, `allOf`, `patternProperties` and unknown keywords with a message that names the keyword. A generated rule set limits the reply to this subset, and the worker validates the result.
- The installer build accepts a certificate thumbprint or a PFX file and signs the executable and the installer. Signing is optional. [Sign a build](docs/releases.md#sign-a-build).
- The Start menu entry, the Installed apps entry and the installer use the same egg mark as the tray. The tray egg, hatchling and attention icons now use the Osaurus palette.

### Testing status

- The tray rows, prompt cache and JSON Schema subset need a run on Snapdragon hardware. The source checks use fixtures.
- The new launcher and tray icons need a visual check on Windows 11 ARM64.
- Signing needs a build with a real certificate. The published installer is unsigned.

### Install or update

Download the Windows ARM64 installer and the matching `.exe.sha256` file from the release. The community installer is unsigned. [Verify the checksum and check prerequisites](docs/releases.md).

If the helper is already installed, right-click **NPU Hybrid** in the notification area and choose **Check for updates**, then **Install update**.
