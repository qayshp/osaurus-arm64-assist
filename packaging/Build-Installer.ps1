#Requires -Version 7.4
[CmdletBinding()]
param(
    [string]$Version,
    [string]$OutputDirectory,
    [string]$PreviewRunNumber,
    [string]$PreviewRunId,
    [string]$PreviewCommit,
    [string]$CertificateThumbprint,
    [string]$PfxPath
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$repo = Split-Path -Parent $PSScriptRoot
$project = Join-Path $PSScriptRoot 'OsaurusArm64Assist.Installer.csproj'
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $repo 'dist' }
$destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$metadata = Get-Content -LiteralPath (Join-Path $repo 'pyproject.toml') -Raw
$match = [regex]::Match($metadata, '(?m)^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"\s*$')
if (-not $match.Success) { throw 'Could not read the helper version from pyproject.toml.' }
$packageVersion = $match.Groups[1].Value
$module = Get-Content -LiteralPath (Join-Path $repo 'src/osaurus_arm64_assist/__init__.py') -Raw
$moduleVersion = [regex]::Match($module, '(?m)^__version__\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"\s*$')
if (-not $moduleVersion.Success -or $moduleVersion.Groups[1].Value -cne $packageVersion) {
    throw 'The version in pyproject.toml must match __version__ in src/osaurus_arm64_assist/__init__.py.'
}
if ($Version -and $Version -cne $packageVersion) {
    throw "Requested version $Version does not match package version $packageVersion."
}
if (-not $IsWindows) { throw 'Run this build on Windows.' }

function Find-SignTool {
    $command = Get-Command -Name 'signtool.exe' -CommandType Application -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $roots = @()
    if (${env:ProgramFiles(x86)}) { $roots += Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\bin' }
    if ($env:ProgramFiles) { $roots += Join-Path $env:ProgramFiles 'Windows Kits\10\bin' }
    foreach ($root in $roots) {
        if (-not (Test-Path -LiteralPath $root)) { continue }
        $versions = Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '\A10\.' } | Sort-Object Name -Descending
        foreach ($version in $versions) {
            foreach ($architecture in @('arm64', 'x64')) {
                $candidate = Join-Path $version.FullName "$architecture\signtool.exe"
                if (Test-Path -LiteralPath $candidate) { return $candidate }
            }
        }
    }
    return $null
}

function Invoke-FileSigning([string]$path) {
    & $script:signTool sign /sha1 $script:signingThumbprint /fd SHA256 /tr 'http://timestamp.digicert.com' /td SHA256 $path
    if ($LASTEXITCODE -ne 0) { throw "signtool.exe failed to sign $path." }
    $signature = Get-AuthenticodeSignature -LiteralPath $path
    if ($signature.Status -ne 'Valid') {
        throw "$path does not have a valid signature: $($signature.StatusMessage)"
    }
}

# Signing is opt-in. A certificate comes from either its thumbprint in the
# current user or machine store, or a PFX file whose password is read from
# OSAURUS_ASSIST_PFX_PASSWORD so no secret lands in the script or a command line.
$signingKeys = @($PSBoundParameters.Keys | Where-Object { $_ -in 'CertificateThumbprint', 'PfxPath' })
$signTool = $null
$signingThumbprint = $null
$importedCertificate = $null
if ($signingKeys.Count) {
    if ($signingKeys.Count -ne 1) { throw 'Supply either -CertificateThumbprint or -PfxPath, not both.' }
    $signTool = Find-SignTool
    if (-not $signTool) { throw 'signtool.exe was not found. Install the Windows SDK, or add signtool.exe to PATH.' }
    if ($PfxPath) {
        $pfx = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($PfxPath)
        if (-not (Test-Path -LiteralPath $pfx -PathType Leaf)) { throw "PFX file not found: $pfx" }
        if (-not $env:OSAURUS_ASSIST_PFX_PASSWORD) { throw 'Set OSAURUS_ASSIST_PFX_PASSWORD to the PFX password before signing.' }
        $securePassword = ConvertTo-SecureString -String $env:OSAURUS_ASSIST_PFX_PASSWORD -AsPlainText -Force
        $importedCertificate = Import-PfxCertificate -FilePath $pfx -CertStoreLocation 'Cert:\CurrentUser\My' -Password $securePassword
        $signingThumbprint = $importedCertificate.Thumbprint
    } else {
        $signingThumbprint = ($CertificateThumbprint -replace '\s', '').ToUpperInvariant()
        if ($signingThumbprint -notmatch '\A[0-9A-F]{40,64}\z') { throw 'Certificate thumbprint must be hexadecimal.' }
        $candidate = Get-ChildItem -Path 'Cert:\CurrentUser\My', 'Cert:\LocalMachine\My' -ErrorAction SilentlyContinue |
            Where-Object { $_.Thumbprint -eq $signingThumbprint -and $_.HasPrivateKey } | Select-Object -First 1
        if (-not $candidate) { throw 'No certificate with this thumbprint and a private key is installed for the current user or machine.' }
    }
}

$previewParameters = @($PSBoundParameters.Keys | Where-Object { $_ -in 'PreviewRunNumber', 'PreviewRunId', 'PreviewCommit' })
$previewManifest = $null
if ($previewParameters.Count) {
    if ($previewParameters.Count -ne 3) { throw 'Supply the preview run number, run ID, and commit together.' }
    $runNumber = 0L
    $runId = 0L
    if ($PreviewRunNumber -notmatch '\A[1-9][0-9]{0,18}\z' -or -not [long]::TryParse($PreviewRunNumber, [ref]$runNumber) -or
        $PreviewRunId -notmatch '\A[1-9][0-9]{0,18}\z' -or -not [long]::TryParse($PreviewRunId, [ref]$runId) -or
        $PreviewCommit -cnotmatch '\A[0-9a-f]{40}\z') {
        throw 'Invalid preview build identity.'
    }
    if ((& git -C $repo rev-parse HEAD) -cne $PreviewCommit) { throw 'Preview commit does not match checked-out HEAD.' }
    $previewManifest = [ordered]@{
        schema_version = 1
        run_number = $runNumber
        run_id = $runId
        commit = $PreviewCommit
        version = $packageVersion
    }
}

$workspace = [IO.Directory]::CreateTempSubdirectory('osaurus-assist-build-')
$packages = Join-Path $workspace.FullName 'packages'
$payload = Join-Path $workspace.FullName 'payload.zip'
$publish = Join-Path $workspace.FullName 'publish'
$intermediate = (Join-Path $workspace.FullName 'obj') + [IO.Path]::DirectorySeparatorChar
$bin = (Join-Path $workspace.FullName 'bin') + [IO.Path]::DirectorySeparatorChar
$properties = @(
    "-p:BaseIntermediateOutputPath=$intermediate",
    "-p:BaseOutputPath=$bin",
    "-p:InstallerPayload=$payload",
    "-p:Version=$packageVersion",
    '-p:ContinuousIntegrationBuild=true'
)

Push-Location -LiteralPath $PSScriptRoot
try {
    & dotnet restore $project --packages $packages --source 'https://api.nuget.org/v3/index.json' @properties
    $projectXml = [xml](Get-Content -LiteralPath $project -Raw)
    $runtimeVersion = $projectXml.Project.PropertyGroup.RuntimeFrameworkVersion
    $runtimePack = Join-Path $packages "microsoft.netcore.app.runtime.win-arm64/$runtimeVersion"

    # Package tracked source and the generated preview manifest, if requested.
    # Fixed ZIP timestamps and ordinal filename order keep packaging reproducible.
    $paths = @(
        & git -C $repo -c core.quotePath=false ls-files -- docs scripts src assets pyproject.toml requirements.lock README.md LICENSE THIRD_PARTY_NOTICES.md CONTRIBUTING.md runtime.lock.json |
            Where-Object { $_ -notlike 'scripts/Test-*.ps1' -and $_ -ne 'scripts/test_loopback_http.py' }
    )
    $files = [Collections.Generic.SortedDictionary[string,string]]::new([StringComparer]::Ordinal)
    foreach ($path in $paths) { $files.Add($path, (Join-Path $repo $path)) }
    $files.Add('Invoke-Installer.ps1', (Join-Path $PSScriptRoot 'Invoke-Installer.ps1'))
    foreach ($notice in @('LICENSE.TXT', 'THIRD-PARTY-NOTICES.TXT')) {
        $files.Add("dotnet/$notice", (Join-Path $runtimePack $notice))
    }
    if ($previewManifest) {
        $previewFile = Join-Path $workspace.FullName 'preview-build.json'
        $json = $previewManifest | ConvertTo-Json -Compress
        [IO.File]::WriteAllText($previewFile, "$json`n", [Text.UTF8Encoding]::new($false))
        $files.Add('preview-build.json', $previewFile)
    }
    $date = [DateTimeOffset]::new(2000, 1, 1, 0, 0, 0, [TimeSpan]::Zero)
    $archive = [IO.Compression.ZipFile]::Open($payload, [IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($file in $files.GetEnumerator()) {
            $entry = $archive.CreateEntry($file.Key, [IO.Compression.CompressionLevel]::Optimal)
            $entry.LastWriteTime = $date
            $source = [IO.File]::OpenRead($file.Value)
            try {
                $target = $entry.Open()
                try { $source.CopyTo($target) } finally { $target.Dispose() }
            } finally { $source.Dispose() }
        }
    } finally { $archive.Dispose() }

    & dotnet publish $project --no-restore -c Release -o $publish @properties
    $publishedFiles = @(Get-ChildItem -LiteralPath $publish -File -Recurse)
    if ($publishedFiles.Count -ne 1 -or $publishedFiles[0].Name -cne 'OsaurusArm64Assist.Installer.exe') {
        throw 'Installer build did not produce exactly one executable.'
    }
    $exe = $publishedFiles[0].FullName
    $reader = [IO.BinaryReader]::new([IO.File]::OpenRead($exe))
    try {
        if ($reader.ReadUInt16() -ne 0x5A4D) { throw 'Missing Windows executable header.' }
        $reader.BaseStream.Position = 0x3C
        $reader.BaseStream.Position = $reader.ReadInt32()
        if ($reader.ReadUInt32() -ne 0x00004550 -or $reader.ReadUInt16() -ne 0xAA64) {
            throw 'Executable is not native Windows ARM64.'
        }
    } finally { $reader.Dispose() }

    $null = [IO.Directory]::CreateDirectory($destination)
    $installer = Join-Path $destination "OsaurusArm64Assist-$packageVersion-win-arm64.exe"
    Copy-Item -LiteralPath $exe -Destination $installer -Force
    if ($signingKeys.Count) {
        Invoke-FileSigning $exe
        Invoke-FileSigning $installer
        Write-Output "Signed with certificate $signingThumbprint"
    }
    if ($previewManifest) { Copy-Item -LiteralPath $previewFile -Destination $destination -Force }
    Write-Output "Built $installer"
} finally {
    if ($importedCertificate) {
        Remove-Item -LiteralPath ("Cert:\CurrentUser\My\" + $importedCertificate.Thumbprint) -Force -ErrorAction SilentlyContinue
    }
    Pop-Location
    # Only remove the isolated directory created by this run.
    $scratchParent = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\')
    if ($workspace.Parent.FullName.Equals($scratchParent, [StringComparison]::OrdinalIgnoreCase) -and
        $workspace.Name.StartsWith('osaurus-assist-build-', [StringComparison]::Ordinal)) {
        Remove-Item -LiteralPath $workspace.FullName -Recurse -Force
    }
}
