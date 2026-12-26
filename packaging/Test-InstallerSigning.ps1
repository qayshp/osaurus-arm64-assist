#Requires -Version 7.4
# Test the build guards without a signing key, certificate store, SDK or network.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'InstallerSigning.ps1')

function Assert-Failure([scriptblock]$Operation, [string]$Expected) {
    try { & $Operation } catch {
        if ($_.Exception.Message -notlike $Expected) { throw }
        return
    }
    throw "Expected failure matching $Expected"
}

function Get-PfxCertificate {
    param($LiteralPath, [securestring]$Password, [switch]$NoPromptForPassword)
    if (-not $Password -or -not $NoPromptForPassword -or $LiteralPath -ne 'test.pfx') { throw 'Invalid PFX request' }
    return $script:certificate
}
function Import-PfxCertificate { throw 'Never import a PFX into the certificate store.' }
function dotnet { throw 'Unexpected build' }
function git {
    if ($env:OSAURUS_ASSIST_PFX_PASSWORD) { throw 'Leaked password to git' }
    return 'a' * 40
}
$builder = Join-Path $PSScriptRoot 'Build-Installer.ps1'
Assert-Failure { & $builder -PfxPath 'missing.pfx' -PreviewRunNumber '1' } 'Supply the preview run*'
Assert-Failure { & $builder -CertificateThumbprint 'invalid' } 'Certificate thumbprint*'
$original = $env:OSAURUS_ASSIST_PFX_PASSWORD
try {
    $env:OSAURUS_ASSIST_PFX_PASSWORD = 'mock'
    Assert-Failure { & $builder -PreviewRunNumber '1' -PreviewRunId '123' -PreviewCommit ('b' * 40) } 'Preview commit does not match*'
    if ($env:OSAURUS_ASSIST_PFX_PASSWORD -ne 'mock') { throw 'The build did not restore the environment.' }
} finally {
    $env:OSAURUS_ASSIST_PFX_PASSWORD = $original
}

function Get-ChildItem {
    param($Path)
    if ($script:source -ne 'installed') { throw 'Unexpected certificate lookup' }
    return $script:certificate
}
function Remove-Item { throw 'Unexpected removal' }
function Set-AuthenticodeSignature {
    param($LiteralPath, $Certificate, $HashAlgorithm)
    if ($Certificate -ne $script:certificate -or $HashAlgorithm -ne 'SHA256') { throw 'Invalid signer or digest' }
    if ($script:failure -eq 'sign') { throw 'Simulated signing failure' }
    return @{ Status = 'Valid' }
}
function Invoke-MockTimestamp {
    if (($args -join ' ') -ne 'timestamp /tr http://timestamp.digicert.com /td SHA256 test.exe') { throw 'Invalid timestamp args' }
    Set-Variable -Name LASTEXITCODE -Scope 1 -Value ([int]($script:failure -eq 'timestamp'))
}
function Get-AuthenticodeSignature {
    param($LiteralPath)
    return @{
        Status = 'Valid'
        SignerCertificate = @{ Thumbprint = if ($script:failure -eq 'signer') { 'other' } else { $script:thumbprint } }
        TimeStamperCertificate = $script:failure -ne 'missing'
    }
}

$thumbprint = 'a' * 40
$expected = @{ sign = 'Simulated signing*'; timestamp = 'SignTool failed*'; signer = 'The installer must*'; missing = 'The installer must*' }
foreach ($source in 'installed', 'pfx') {
    $options = if ($source -eq 'installed') { @{ CertificateThumbprint = $thumbprint } }
        else { @{ PfxPath = 'test.pfx'; PfxPassword = [securestring]::new() } }
    foreach ($failure in 'none', 'sign', 'timestamp', 'signer', 'missing') {
        $certificate = [pscustomobject]@{ HasPrivateKey = $true; Thumbprint = $thumbprint; Disposed = $false }
        $certificate | Add-Member ScriptMethod Dispose { $this.Disposed = $true }
        $sign = { Invoke-InstallerSigning -Path 'test.exe' -SignTool 'Invoke-MockTimestamp' @options }
        if ($failure -eq 'none') { $null = & $sign } else { Assert-Failure $sign $expected[$failure] }
        if (-not $certificate.Disposed) { throw "Certificate handle left open after $source/$failure" }
    }
}
Write-Output 'Installer signing guards passed with simulated certificates and signatures.'
