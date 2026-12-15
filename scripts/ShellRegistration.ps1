function Get-AssistShellRegistration {
    param([Parameter(Mandatory=$true)][string]$RootPath)
    $root = Assert-AssistInstallation $RootPath
    $id = Get-AssistInstallationId $root
    $displayName = 'Osaurus ARM64 Assist'
    $localAppData = [Environment]::GetFolderPath('LocalApplicationData')
    $programs = [Environment]::GetFolderPath('Programs')
    if (-not $programs -or -not $localAppData) { throw 'The current-user Windows Programs or Local AppData folder is unavailable.' }
    if ($root -ine (Join-Path $localAppData 'OsaurusArm64Assist')) { $displayName += " ($id)" }
    $powershell = Join-Path ([Environment]::SystemDirectory) 'WindowsPowerShell\v1.0\powershell.exe'
    $scripts = Join-Path $root 'app\scripts'
    $icon = Join-Path $root 'app\assets\OsaurusArm64Assist.ico'
    $options = '-NoProfile -NonInteractive -ExecutionPolicy Bypass'
    $rootArgument = Quote-AssistArgument $root
    $launch = Quote-AssistArgument (Join-Path $scripts 'Start-AutoStart.ps1')
    $remove = Quote-AssistArgument (Join-Path $scripts 'Uninstall.ps1')
    return [pscustomobject]@{
        installation_id = $id
        root = $root
        display_name = $displayName
        registry_path = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\OsaurusArm64Assist-' + $id
        uninstall_command = "$(Quote-AssistArgument $powershell) $options -File $remove -RootPath $rootArgument -FromInstalledApps"
        shortcut_path = Join-Path $programs ($displayName + '.lnk')
        target_path = $powershell
        arguments = "$options -WindowStyle Hidden -File $launch -RootPath $rootArgument -FromStartMenu"
        working_directory = $localAppData
        description = "$script:AssistProduct Start menu $id"
        icon_location = "$icon,0"
    }
}

function Get-AssistShortcutIconKey {
    param([AllowEmptyString()][string]$IconLocation)
    if (-not $IconLocation) { return '' }
    return (($IconLocation -replace '"', '') -replace '\s*,\s*', ',').Trim()
}

function Test-AssistShortcutUsesDefaultIcon {
    param([AllowEmptyString()][string]$IconLocation)
    # 0.1.7 and earlier shortcuts have no dedicated icon. Windows reports an
    # empty value or a bare index for them. A user-chosen icon is left alone.
    return (-not $IconLocation -or $IconLocation -match '^\s*(,\s*-?\d+)?\s*$')
}

function Assert-AssistShellRegistration {
    param([Parameter(Mandatory=$true)]$Entry)
    Assert-AssistPathAncestors $Entry.shortcut_path
    if (Test-Path -LiteralPath $Entry.shortcut_path) {
        if (-not (Test-Path -LiteralPath $Entry.shortcut_path -PathType Leaf)) {
            throw 'A directory occupies the Start menu shortcut path. It was preserved.'
        }
        $actual = Get-AssistShortcutProperties $Entry.shortcut_path
        if ($actual.target_path -ine $Entry.target_path -or $actual.working_directory -ine $Entry.working_directory -or
            $actual.arguments -cne $Entry.arguments -or $actual.description -cne $Entry.description) {
            throw 'The Start menu shortcut does not match this installation. It was preserved.'
        }
    }
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($Entry.registry_path)
    try {
        if ($key -and ($key.GetValue('AssistProduct') -cne $script:AssistProduct -or
            $key.GetValue('AssistInstallationId') -cne $Entry.installation_id -or
            $key.GetValue('InstallLocation') -ine $Entry.root -or
            $key.GetValue('UninstallString') -cne $Entry.uninstall_command -or $key.SubKeyCount)) {
            throw 'The Installed apps entry does not match this installation. It was preserved.'
        }
    } finally { if ($key) { $key.Dispose() } }
}

function Register-AssistShellEntries {
    param([Parameter(Mandatory=$true)]$Entry, [Parameter(Mandatory=$true)][string]$Version)
    Assert-AssistShellRegistration $Entry
    $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($Entry.registry_path)
    try {
        $key.SetValue('AssistProduct', $script:AssistProduct)
        $key.SetValue('AssistInstallationId', $Entry.installation_id)
        $key.SetValue('InstallLocation', $Entry.root)
        $key.SetValue('UninstallString', $Entry.uninstall_command)
        $key.SetValue('DisplayVersion', $Version)
        $key.SetValue('Publisher', 'Osaurus ARM64 Assist community')
        $key.SetValue('NoModify', 1)
        $key.SetValue('NoRepair', 1)
        $key.SetValue('DisplayName', $Entry.display_name)
        $key.SetValue('DisplayIcon', $Entry.icon_location)
    } finally { $key.Dispose() }
    if (-not (Test-Path -LiteralPath $Entry.shortcut_path)) {
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Entry.shortcut_path) | Out-Null
        New-AssistShortcut $Entry
    } else {
        $actual = Get-AssistShortcutProperties $Entry.shortcut_path
        if (Test-AssistShortcutUsesDefaultIcon $actual.icon_location) {
            New-AssistShortcut $Entry -Replace
        }
    }
    Assert-AssistShellRegistration $Entry
}

function Unregister-AssistShellEntries {
    param([Parameter(Mandatory=$true)]$Entry)
    Assert-AssistShellRegistration $Entry
    if (Test-Path -LiteralPath $Entry.shortcut_path) { Remove-Item -LiteralPath $Entry.shortcut_path -Force }
    [Microsoft.Win32.Registry]::CurrentUser.DeleteSubKey($Entry.registry_path, $false)
}
