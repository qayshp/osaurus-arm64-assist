[CmdletBinding()]
param([string]$RootPath, [switch]$Json)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Common.ps1')
$root = Assert-AssistInstallation (Resolve-AssistRoot $RootPath)
$statePath = Join-Path $root 'state/server.json'
$result = [ordered]@{installed=$true;root=$root;running=$false;healthy=$false;model_ready=$false;port=$null;pid=$null;identity_matches=$false;idle_policy=$null;model_sync=$null;
    auto_start=$true;startup_registered=$false;startup_user_disabled=$false;supervisor_running=$false;supervisor_status=$null;osaurus_app_state=$null;automatic_error=$null;
    tray_registered=$false;show_experimental_models=$false;update_status=$null;update_version=$null
    update_channel=$null;preview_run_number=$null;preview_commit=$null}
$config = Read-AssistJson (Join-Path $root 'config.json')
if ($config.PSObject.Properties['auto_start']) { $result.auto_start=[bool]$config.auto_start }
try {
    $registration = Assert-AssistAutoRegistration $root
    if ($registration) {
        $result.startup_registered = Test-Path -LiteralPath $registration.shortcut_path -PathType Leaf
        $result.startup_user_disabled = Test-AssistStartupUserDisabled $registration.shortcut_path
    }
} catch { $result.automatic_error='startup_registration_conflict' }
$supervisorPath = Join-Path $root 'state/supervisor.json'
Assert-AssistPathAncestors $supervisorPath
if (Test-Path -LiteralPath $supervisorPath) {
    try {
        $supervisor = Read-AssistJson $supervisorPath
        $result.supervisor_running = Test-AssistSupervisorIdentity $supervisor $root
        if ($result.supervisor_running) {
            $result.supervisor_status=$supervisor.status; $result.osaurus_app_state=$supervisor.app_state
            if ($supervisor.PSObject.Properties['tray_registered']) { $result.tray_registered=$supervisor.tray_registered -eq $true }
            if ($supervisor.PSObject.Properties['show_experimental_models']) { $result.show_experimental_models=$supervisor.show_experimental_models -eq $true }
            if ($supervisor.PSObject.Properties['update_status']) { $result.update_status=$supervisor.update_status }
            if ($supervisor.PSObject.Properties['update_version']) { $result.update_version=$supervisor.update_version }
            foreach ($property in @('update_channel','preview_run_number','preview_commit')) {
                if ($supervisor.PSObject.Properties[$property]) { $result[$property] = $supervisor.$property }
            }
            if ($supervisor.last_error) { $result.automatic_error=$supervisor.last_error }
        } elseif (-not $result.automatic_error) { $result.automatic_error='supervisor_identity_mismatch' }
    } catch { $result.automatic_error='supervisor_tracking_invalid' }
}
if (Test-Path -LiteralPath $statePath) {
    $state = Read-AssistJson $statePath
    $result.port = $state.port; $result.pid = $state.identity.pid
    $result.identity_matches = Test-AssistServerIdentity $state.identity $root
    $result.running = $result.identity_matches
    if ($result.identity_matches) {
        $health = Get-AssistHealth ([int]$state.port)
        $result.healthy = [bool]($health -and $health.service -eq 'osaurus-arm64-assist' -and $health.instance_id -eq $state.instance_id)
        if ($result.healthy -and $health.PSObject.Properties['model_ready']) { $result.model_ready = $health.model_ready -eq $true }
        if ($result.healthy -and $health.PSObject.Properties.Name -contains 'idle_policy') { $result.idle_policy = $health.idle_policy }
        if ($result.healthy -and $health.PSObject.Properties.Name -contains 'model_sync') { $result.model_sync = $health.model_sync }
    }
}
if ($Json) { $result | ConvertTo-Json -Depth 5 } else { [pscustomobject]$result | Format-List }
