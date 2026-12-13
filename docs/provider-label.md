# Provider label and upgrade migration

The default provider label is **NPU Hybrid**. This display name covers the helper's Hybrid, CPU and GPU profiles as well as requests delegated to Osaurus. Check [which engine answered](support-and-troubleshooting.md#check-which-engine-answered) to identify the route.

Osaurus API clients use `<provider-id>/<helper-profile-id>`. Get the provider ID from `owned_by` for the selected model in Osaurus's `/v1/models` response. The helper's own API uses the raw profile ID. Preserve the full inner ID, including any `osaurus/` prefix. [Routing example and verification](osaurus-1.0.4-compatibility.md)

## Connect or rename the provider

Fresh connections use the concise name. When upgrading an already connected installation, the installer reconnects its existing owned provider. An unchanged legacy default, **Osaurus ARM64 Assist**, is renamed in place. Existing custom labels are preserved unless you explicitly pass a new `-ProviderName`.

If only the picker entry is missing, [check readiness and model discovery](support-and-troubleshooting.md#start-here) first. To connect or migrate the provider, use the installed scripts from PowerShell. Adjust `$AssistRoot` for a custom installation. The connector starts Osaurus and the helper as needed.

```powershell
$AssistRoot = Join-Path $env:LOCALAPPDATA 'OsaurusArm64Assist'
$AssistScripts = Join-Path $AssistRoot 'app\scripts'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$AssistScripts\Connect-Osaurus.ps1" -RootPath $AssistRoot -RespectStartupDisabled
```

For a deliberate custom label, append `-ProviderName 'My local AI'` to the same command. If Osaurus itself uses a different local port, specify its loopback origin with `-OsaurusUrl`. This also sets the source for model and idle preferences.

## Change the helper port

The helper's port (default 8082) is part of the registered provider URL. An ordinary reconnect refuses to change that URL in place. Changing an existing connection removes the owned provider and its credential, then creates a new registration. The provider ID can change. Keep the old label handy and plan to reselect any saved provider references.

1. For a fresh, disconnected `-NoAutoStart` installation, skip to step 3. For an existing connection, wait for inference to finish and move any agents or defaults using this provider to a different model.
2. With `$AssistRoot` and `$AssistScripts` set as above, run the installed `Disconnect-Osaurus.ps1` with `-RootPath $AssistRoot`, then `Stop.ps1` with the same argument. Stop if either reports an error. Leave ownership records intact.
3. Set `port` in the installation's `config.json` to an [unused port](hardware-checklist.md#check-python-and-the-port) between 1024 and 65535. Preserve the API key and other settings.
4. Run the connection command above, adding any custom label or Osaurus origin. Confirm the new port and `healthy: true` in [Status.ps1](support-and-troubleshooting.md#start-here), then reselect the model in Osaurus. A manual install remains manual unless you [enable automatic startup](automatic-lifecycle.md#disable-automatic-management).

## How an in-place rename preserves identity

The migration uses Osaurus's typed **PUT `/admin/providers/{existing-id}`** update with a JSON object containing only `name`. On the installed Osaurus 1.0.3 implementation, the update clones the existing provider and retains its ID, API key/reference, URL, enabled/default-model settings and headers when those fields are omitted. It does not delete/recreate the provider or rewrite its credential. Model IDs and agent/default-agent references therefore keep the same identity. The compact label is not a model rename.

Before updating, the connector verifies the installation marker, unique recorded provider, API ID, type, endpoint, enabled state and presence of its credential. Another provider already using the requested name, a changed endpoint/identity, or ambiguous ownership causes a refusal. It preserves those records for inspection rather than adopting an unrelated provider.

Registration writes are atomic, and connection/removal operations share a per-installation lock. The connector records pending rename intent before the HTTP request. If a response or final state write is interrupted, reconnecting can recognize either the previous or intended label by the same provider ID and complete the operation. Disconnecting resolves that same pending identity before its usual scoped removal; it does not create a replacement provider. If unexpected provider settings changed concurrently, the pending record is retained for review instead of blindly overwriting those changes.

The registration file under the private installation's `state` directory contains ownership/reference metadata. Keep it private and do not edit it to claim a different provider. `Status.ps1 -Json` checks the running companion; the Osaurus provider/model picker identifies available entries. A successful label update alone does not load a model or demonstrate NPU execution.

The source contract was verified by metadata/IL inspection of the installed Windows app. Isolated PowerShell 5.1/7 tests cover the migration, collisions, edited/foreign records, interrupted HTTP updates and custom-label preservation. A local HTTP fixture checks UTF-8 name-only PUT, proxy bypass and redirect refusal. These checks use synthetic providers and never alter the user's application configuration.
