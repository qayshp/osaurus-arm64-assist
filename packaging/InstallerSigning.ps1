#Requires -Version 7.4

function Invoke-InstallerSigning([string]$Path, [string]$SignTool, [string]$PfxPath,
                                 [securestring]$PfxPassword, [string]$CertificateThumbprint) {
    $ErrorActionPreference = 'Stop'
    $certificate = $null
    try {
        if ($PfxPath) {
            # Sign with the object directly. Importing a PFX into My and then
            # deleting by thumbprint can remove someone else's certificate.
            $certificate = Get-PfxCertificate -LiteralPath $PfxPath -Password $PfxPassword -NoPromptForPassword
        } else {
            $certificate = Get-ChildItem -Path 'Cert:\CurrentUser\My', 'Cert:\LocalMachine\My' |
                Where-Object { $_.Thumbprint -eq $CertificateThumbprint -and $_.HasPrivateKey } |
                Select-Object -First 1
        }
        if (-not $certificate.HasPrivateKey) { throw 'A signing certificate with its private key is required.' }
        $expected = $certificate.Thumbprint
        $signed = Set-AuthenticodeSignature -LiteralPath $Path -Certificate $certificate -HashAlgorithm SHA256
        if ($signed.Status -ne 'Valid') { throw "Could not sign the installer: $($signed.StatusMessage)" }
    } finally {
        if ($certificate) { $certificate.Dispose() }
    }

    # Keep the RFC 3161 timestamp separate so SignTool never needs the PFX.
    & $SignTool timestamp /tr 'http://timestamp.digicert.com' /td SHA256 $Path
    if ($LASTEXITCODE -ne 0) { throw 'SignTool failed to timestamp the installer.' }
    $signature = Get-AuthenticodeSignature -LiteralPath $Path
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Thumbprint -ne $expected -or
        -not $signature.TimeStamperCertificate) {
        throw 'The installer must have a valid signature from the selected certificate and a timestamp.'
    }
    Write-Output "Signed with certificate $expected"
}
