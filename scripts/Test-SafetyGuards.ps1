[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Common.ps1')
. (Join-Path $PSScriptRoot 'ShellRegistration.ps1')
. (Join-Path $PSScriptRoot 'Install-Preview.ps1')
$base = Join-Path ([IO.Path]::GetTempPath()) ('OsaurusAssistSafety-' + [guid]::NewGuid().ToString())
$root = Join-Path $base 'install'
$outside = Join-Path $base 'outside'
$helper = $null; $helperIdentity = $null; $junctions = @(); $passed = New-Object 'Collections.Generic.List[string]'
$shellRegistration = $null
function Assert-Test {
    param([bool]$Condition,[string]$Name)
    if (-not $Condition) { throw "Safety assertion failed: $Name" }
    $passed.Add($Name)
}
function Assert-Refusal {
    param([scriptblock]$Action,[string]$Name)
    $refused=$false
    try { & $Action | Out-Null } catch { $refused=$true }
    Assert-Test $refused $Name
}
try {
    New-Item -ItemType Directory -Force -Path $root,$outside,(Join-Path $root 'state') | Out-Null
    $sentinel = Join-Path $outside 'preserve.txt'
    [IO.File]::WriteAllText($sentinel,'outside sentinel')
    Write-AssistJson (Join-Path $root '.osaurus-arm64-assist-install.json') @{product=$script:AssistProduct;root=$root;installation_id=[guid]::NewGuid().ToString()}
    Write-AssistJson (Join-Path $root 'config.json') @{schema_version=1;models=@();port=65000;api_key=('x'*48)}
    $payload = Join-Path $base 'setup fixture'
    $payloadScripts = Join-Path $payload 'scripts'
    New-Item -ItemType Directory -Force -Path $payloadScripts | Out-Null
    $installerEntry = Join-Path $payload 'Invoke-Installer.ps1'
    Copy-Item -LiteralPath (Join-Path (Split-Path -Parent $PSScriptRoot) 'packaging/Invoke-Installer.ps1') -Destination $installerEntry
    $fixtureCommon = Join-Path $payloadScripts 'Common.ps1'
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Common.ps1') -Destination $fixtureCommon
    Add-Content -LiteralPath $fixtureCommon -Value "`nfunction Get-AssistOsaurus { return 'fixture only' }"
    [IO.File]::WriteAllText((Join-Path $payloadScripts 'Install.ps1'), @'
param([string]$RootPath, [string]$PythonPath, [switch]$ConnectOsaurus, [switch]$PreviewUpdate)
if ($PreviewUpdate) { exit 75 }
[pscustomobject]@{root=$RootPath;python=$PythonPath;connect=$ConnectOsaurus.IsPresent;connect_bound=$PSBoundParameters.ContainsKey('ConnectOsaurus')}
'@)
    $setup = & $installerEntry
    Assert-Test ($setup.connect -and $setup.connect_bound -and -not $setup.root) 'ordinary setup requests Osaurus connection'
    $fixturePython = Join-Path $base 'Python fixture.exe'
    $upgrade = & $installerEntry -RootPath $root -PythonPath $fixturePython
    Assert-Test ($upgrade.root -eq $root -and $upgrade.python -eq $fixturePython -and -not $upgrade.connect_bound) 'explicit-root upgrade preserves connection choice'
    Assert-Refusal { & $installerEntry -RootPath $outside } 'explicit-root upgrade rejects an unowned directory'
    Assert-Refusal { & $installerEntry -PreviewUpdate } 'preview installer requires an explicit root'
    Assert-Refusal { & $installerEntry -RootPath $outside -PreviewUpdate } 'preview installer refuses an unowned directory'
    Assert-Refusal { & $installerEntry -RootPath $root -PythonPath $fixturePython -PreviewUpdate } 'preview installer preserves the owned Python environment'
    & $installerEntry -RootPath $root -PreviewUpdate
    Assert-Test ($LASTEXITCODE -eq 75) 'preview installer forwards the deferred status'
    $previewBuild = @{schema_version=1;run_number=4;run_id=41;commit=('a'*40);version='0.1.7'}
    Write-AssistJson (Join-Path $payload 'preview-build.json') $previewBuild
    $previewStatus = Invoke-AssistPreviewInstall -RootPath $root -SourceRoot $payload
    Assert-Test ($previewStatus -eq 75) 'unattended setup defers without opt-in'
    $preference = Join-Path $root 'state/preview-updates.json'
    Write-AssistJson $preference @{schema_version=1;installation_id=[guid]::NewGuid().ToString();enabled=$true}
    $previewStatus = Invoke-AssistPreviewInstall -RootPath $root -SourceRoot $payload
    Assert-Test ($previewStatus -eq 75) 'an opt-in for a different installation cannot authorize preview setup'
    Write-AssistJson $preference @{schema_version=1;installation_id=(Get-AssistInstallationId $root);enabled=$true}
    New-Item -ItemType Directory -Path (Join-Path $root 'app') | Out-Null
    Write-AssistJson (Join-Path $root 'app/preview-build.json') $previewBuild
    $previewStatus = Invoke-AssistPreviewInstall -RootPath $root -SourceRoot $payload
    Assert-Test ($previewStatus -eq 0) 'reapplying the installed preview is a no-op'
    Assert-Refusal { Resolve-AssistRoot ([IO.Path]::GetPathRoot($root)) } 'drive root refused'
    Assert-Refusal { Resolve-AssistRoot $env:USERPROFILE } 'profile root refused'
    $alias = Join-Path $base 'alias'
    New-Item -ItemType Junction -Path $alias -Target $outside | Out-Null; $junctions += $alias
    Assert-Refusal { Resolve-AssistRoot $alias } 'root junction refused'
    Assert-Refusal { Resolve-AssistRoot (Join-Path $alias 'nested-install') } 'ancestor junction refused'
    [IO.Directory]::Delete($alias); $junctions = @($junctions | Where-Object {$_ -ne $alias})
    $nested = Join-Path $root 'nested-link'
    New-Item -ItemType Junction -Path $nested -Target $outside | Out-Null; $junctions += $nested
    Assert-Refusal { Assert-AssistNoReparsePoints $root } 'nested junction refused'
    [IO.Directory]::Delete($nested); $junctions = @($junctions | Where-Object {$_ -ne $nested})
    $weights = Join-Path $root 'user-model.gguf'
    [IO.File]::WriteAllText($weights,'synthetic model-preservation fixture')
    Write-AssistJson (Join-Path $root 'config.json') @{schema_version=1;models=@(@{id='fixture';path=$weights;mode='cpu'});port=65000;api_key=('x'*48)}
    Assert-Refusal { & (Join-Path $PSScriptRoot 'Uninstall.ps1') -RootPath $root } 'configured model inside install refused'
    Assert-Test (Test-Path -LiteralPath $weights) 'configured model preserved'
    Write-AssistJson (Join-Path $root 'config.json') @{schema_version=1;models=@();port=65000;api_key=('x'*48)}
    Assert-Refusal { Assert-AssistModelsOutsideInstallation $root } 'unregistered GGUF inside install refused'
    Remove-Item -LiteralPath $weights -Force
    $idle = Join-Path $base 'idle.ps1'
    [IO.File]::WriteAllText($idle,'Start-Sleep -Seconds 45')
    $powershell = (Get-Process -Id $PID).Path
    $helper = Start-Process -FilePath $powershell -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File ' + (Quote-AssistArgument $idle)) -WindowStyle Hidden -PassThru
    $helperIdentity = Get-AssistProcessIdentity $helper.Id
    Assert-Test ([bool]$helperIdentity) 'test helper identity captured'
    Assert-Test (Test-AssistProcessIdentity $helperIdentity) 'matching process identity accepted'
    $bad = [pscustomobject]@{pid=$helperIdentity.pid;start_time_utc='2000-01-01T00:00:00.0000000Z';executable=$helperIdentity.executable;command_line_sha256=$helperIdentity.command_line_sha256}
    Assert-Test (-not (Test-AssistProcessIdentity $bad)) 'reused or mismatched PID rejected'
    Write-AssistJson (Join-Path $root 'state/server.json') @{identity=$bad;port=65000;instance_id='fixture';launcher_identity=$null}
    & (Join-Path $PSScriptRoot 'Stop.ps1') -RootPath $root
    Assert-Test (-not $helper.HasExited) 'stale PID cleanup preserves reused process'
    Assert-Test (-not (Test-Path -LiteralPath (Join-Path $root 'state/server.json'))) 'stale server tracking removed'
    Assert-Test (-not (Test-AssistServerIdentity $helperIdentity $root)) 'unrelated process rejected as server'
    Write-AssistJson (Join-Path $root 'state/server.json') @{identity=$helperIdentity;port=65000;instance_id='fixture';launcher_identity=$null}
    Assert-Refusal { & (Join-Path $PSScriptRoot 'Stop.ps1') -RootPath $root } 'stop preserves unrelated process'
    Assert-Test (-not $helper.HasExited) 'unrelated process remains alive'
    Assert-Refusal { & (Join-Path $PSScriptRoot 'Uninstall.ps1') -RootPath $root } 'uninstall refuses unrelated recorded process'
    Assert-Test (Test-Path -LiteralPath (Join-Path $root '.osaurus-arm64-assist-install.json')) 'failed uninstall retains installation'
    & (Join-Path $PSScriptRoot 'Uninstall.ps1') -RootPath $root -WhatIf
    Assert-Test (Test-Path -LiteralPath $root) 'what-if uninstall preserves installation'
    Remove-Item -LiteralPath (Join-Path $root 'state/server.json') -Force
    $externalWeights = Join-Path $outside 'external-model.gguf'
    [IO.File]::WriteAllText($externalWeights,'external model fixture')
    Write-AssistJson (Join-Path $root 'config.json') @{schema_version=1;models=@(@{id='outside';path=$externalWeights;mode='cpu'});port=65000;api_key=('x'*48)}
    New-Item -ItemType Directory -Force -Path (Join-Path $root 'app/assets') | Out-Null
    [IO.File]::WriteAllBytes((Join-Path $root 'app/assets/OsaurusArm64Assist.ico'), [byte[]](0,0,1,0))
    $shellRegistration = Get-AssistShellRegistration $root
    Assert-Test ($shellRegistration.display_name.EndsWith("($($shellRegistration.installation_id))")) 'custom root has a distinct Windows app name'
    Register-AssistShellEntries $shellRegistration '0.0.0'
    Assert-Test (Test-Path -LiteralPath $shellRegistration.shortcut_path -PathType Leaf) 'per-user Start menu shortcut created'
    $shortcut = Get-AssistShortcutProperties $shellRegistration.shortcut_path
    Assert-Test ((Get-AssistShortcutIconKey $shortcut.icon_location) -ieq (Get-AssistShortcutIconKey $shellRegistration.icon_location)) 'Start menu shortcut uses the app icon'
    $shortcutHash = (Get-FileHash -LiteralPath $shellRegistration.shortcut_path).Hash
    Register-AssistShellEntries $shellRegistration '0.0.1'
    Assert-Test ((Get-FileHash -LiteralPath $shellRegistration.shortcut_path).Hash -eq $shortcutHash) 'upgrade preserves the existing Start menu shortcut'
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut($shellRegistration.shortcut_path)
    $link.IconLocation = ',0'
    $link.Save()
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($link)
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($shell)
    Register-AssistShellEntries $shellRegistration '0.0.1'
    $shortcut = Get-AssistShortcutProperties $shellRegistration.shortcut_path
    Assert-Test ((Get-AssistShortcutIconKey $shortcut.icon_location) -ieq (Get-AssistShortcutIconKey $shellRegistration.icon_location)) 'upgrade adds the app icon to an owned shortcut'
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($shellRegistration.registry_path, $true)
    try {
        Assert-Test ($key.GetValue('DisplayVersion') -eq '0.0.1') 'upgrade refreshes the Installed apps version'
        Assert-Test ($key.GetValue('DisplayName') -eq $shellRegistration.display_name) 'Windows entries use the same application name'
        Assert-Test ($key.GetValue('DisplayIcon') -eq $shellRegistration.icon_location) 'Installed apps entry uses the app icon'
        $key.SetValue('UninstallString', 'foreign-entry')
        try {
            Assert-Refusal { & (Join-Path $PSScriptRoot 'Uninstall.ps1') -RootPath $root } 'uninstall refuses a changed Installed apps command'
            Assert-Test (Test-Path -LiteralPath $root) 'refusing a foreign entry preserves the installation'
        } finally { $key.SetValue('UninstallString', $shellRegistration.uninstall_command) }
    } finally { $key.Dispose() }
    $originalLink = [IO.File]::ReadAllBytes($shellRegistration.shortcut_path)
    [IO.File]::WriteAllText($shellRegistration.shortcut_path, 'foreign shortcut')
    try {
        Assert-Refusal { Register-AssistShellEntries $shellRegistration '0.0.2' } 'registration refuses a foreign Start menu shortcut'
        Assert-Test ((Get-Content -LiteralPath $shellRegistration.shortcut_path -Raw) -eq 'foreign shortcut') 'foreign Start menu shortcut preserved'
    } finally { [IO.File]::WriteAllBytes($shellRegistration.shortcut_path, $originalLink) }
    & (Join-Path $PSScriptRoot 'Uninstall.ps1') -RootPath $root
    Assert-Test (-not (Test-Path -LiteralPath $root)) 'owned installation uninstalled successfully'
    Assert-Test (-not (Test-Path -LiteralPath $shellRegistration.shortcut_path)) 'uninstall removes the owned Start menu shortcut'
    $removedKey = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($shellRegistration.registry_path)
    try { Assert-Test ($null -eq $removedKey) 'uninstall removes the owned Installed apps entry' }
    finally { if ($removedKey) { $removedKey.Dispose() } }
    Assert-Test ((Get-Content -LiteralPath $externalWeights -Raw) -eq 'external model fixture') 'external model survives uninstall'
    Assert-Test (-not $helper.HasExited) 'external process survives successful uninstall'
    Assert-Test ((Get-Content -LiteralPath $sentinel -Raw) -eq 'outside sentinel') 'outside sentinel preserved'
    [pscustomobject]@{passed=$passed.Count;checks=@($passed)} | ConvertTo-Json -Depth 4
} finally {
    if ($shellRegistration) { Unregister-AssistShellEntries $shellRegistration }
    if ($helperIdentity -and (Test-AssistProcessIdentity $helperIdentity)) { Stop-Process -Id $helperIdentity.pid -ErrorAction SilentlyContinue }
    foreach ($junction in $junctions) { if (Test-Path -LiteralPath $junction) { [IO.Directory]::Delete($junction) } }
    if (Test-Path -LiteralPath $base) {
        $checked = [IO.Path]::GetFullPath($base)
        $prefix = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\') + '\OsaurusAssistSafety-'
        if (-not $checked.StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)) { throw 'Fixture cleanup target escaped its temporary sandbox.' }
        Assert-AssistNoReparsePoints $checked
        Remove-Item -LiteralPath $checked -Recurse -Force
    }
}

# Intentional installer failures leave LASTEXITCODE set even when their assertions pass.
exit 0
