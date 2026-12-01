[CmdletBinding()]
param([string]$PythonPath, [string]$RootPath, [switch]$VerifyPayload, [switch]$PreviewUpdate)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$scripts = Join-Path $PSScriptRoot 'scripts'
$install = Join-Path $scripts 'Install.ps1'
$null = Get-Command -Name 'Microsoft.PowerShell.Utility\Get-FileHash' -ErrorAction Stop

if ($VerifyPayload) {
    if ([Environment]::CurrentDirectory -eq $PSScriptRoot) {
        throw 'Setup processes must start with a working directory outside the temporary payload.'
    }
    $scriptFiles = @((Get-Item -LiteralPath $PSCommandPath)) + @(Get-ChildItem -LiteralPath $scripts -Filter '*.ps1' -File)
    foreach ($scriptFile in $scriptFiles) {
        $parseErrors = $null
        $null = [System.Management.Automation.Language.Parser]::ParseFile($scriptFile.FullName, [ref]$null, [ref]$parseErrors)
        if ($parseErrors) { throw ('Packaged PowerShell parse failed for {0}: {1}' -f $scriptFile.Name, $parseErrors[0].Message) }
    }
    Write-Host "Verified $($scriptFiles.Count) packaged PowerShell scripts."
    return
}

. (Join-Path $scripts 'Common.ps1')
if ($PreviewUpdate) {
    if (-not $RootPath -or $PythonPath) { throw 'A preview update requires an owned RootPath and its installed Python.' }
    try {
        $owned = Assert-AssistInstallation (Resolve-AssistRoot $RootPath)
        & $install -RootPath $owned -PreviewUpdate
        exit $LASTEXITCODE
    } catch {
        [Console]::Error.WriteLine("Preview setup stopped: $($_.Exception.Message)`n$($_.ScriptStackTrace)")
        exit 1
    }
}
# Check the app prerequisite before modifying an installation.
$null = Get-AssistOsaurus
$arguments = @{}
if ($PythonPath) { $arguments.PythonPath = $PythonPath }
if ($RootPath) {
    # A tray update reconnects only an existing owned provider.
    $arguments.RootPath = Assert-AssistInstallation (Resolve-AssistRoot $RootPath)
} else {
    $arguments.ConnectOsaurus = $true
}
& $install @arguments
