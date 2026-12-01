function Read-AssistPreviewBuild {
    param([Parameter(Mandatory=$true)][string]$Path)
    Assert-AssistPathAncestors $Path
    $build = Read-AssistJson $Path
    if (($build.schema_version -isnot [int] -and $build.schema_version -isnot [long]) -or
        $build.schema_version -ne 1 -or $build.commit -cnotmatch '^[0-9a-f]{40}$' -or
        $build.version -cnotmatch '^[0-9]+\.[0-9]+\.[0-9]+$' -or -not ($build.version -as [version]) -or
        ($build.run_number -isnot [int] -and $build.run_number -isnot [long]) -or $build.run_number -lt 1 -or
        ($build.run_id -isnot [int] -and $build.run_id -isnot [long]) -or $build.run_id -lt 1) {
        throw 'The preview package has an invalid build manifest.'
    }
    return $build
}

function Test-AssistPreviewOptIn {
    param([string]$Path, [string]$InstallationId)
    Assert-AssistPathAncestors $Path
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    $preference = Read-AssistJson $Path
    return (($preference.schema_version -is [int] -or $preference.schema_version -is [long]) -and
        $preference.schema_version -eq 1 -and $preference.installation_id -ceq $InstallationId -and
        $preference.enabled -is [bool] -and $preference.enabled)
}

function Invoke-AssistPreviewPython {
    param([string]$Python, [string[]]$Arguments)
    # The old watcher can exit while setup is still running. Start Python with
    # its own windowless console context and explicit output pipes.
    $start = New-Object Diagnostics.ProcessStartInfo
    $start.FileName = $Python
    $start.Arguments = (@($Arguments | ForEach-Object { Quote-AssistArgument $_ }) -join ' ')
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $process = [Diagnostics.Process]::Start($start)
    try {
        $output = $process.StandardOutput.ReadToEndAsync()
        $errors = $process.StandardError.ReadToEndAsync()
        $process.WaitForExit()
        $stdout = $output.GetAwaiter().GetResult().TrimEnd()
        $stderr = $errors.GetAwaiter().GetResult()
        if ($stderr) { [Console]::Error.Write($stderr) }
        if ($process.ExitCode -ne 0) { throw "Preview Python command failed with exit code $($process.ExitCode). $stdout" }
        return $stdout
    } finally { $process.Dispose() }
}

function New-AssistPreviewWheel {
    param([string]$Python, [string]$App, [string]$OutputDirectory)
    Invoke-AssistPreviewPython $Python @('-I','-m','pip','--isolated','wheel','--disable-pip-version-check',
        '--no-index','--no-deps','--no-build-isolation','--wheel-dir',$OutputDirectory,$App) | Out-Host
    $wheels = @(Get-ChildItem -LiteralPath $OutputDirectory -File -Filter 'osaurus_arm64_assist-*.whl')
    if ($wheels.Count -ne 1) { throw 'Preview setup expected exactly one companion wheel.' }
    return $wheels[0].FullName
}

function Install-AssistPreviewWheel {
    param([string]$Python, [string]$Wheel)
    Invoke-AssistPreviewPython $Python @('-I','-m','pip','--isolated','install','--disable-pip-version-check',
        '--no-index','--no-deps','--force-reinstall',$Wheel) | Out-Host
}

function Invoke-AssistPreviewInstall {
    param([Parameter(Mandatory=$true)][string]$RootPath,[Parameter(Mandatory=$true)][string]$SourceRoot)
    $root = Assert-AssistInstallation $RootPath
    $installationId = Get-AssistInstallationId $root
    $build = Read-AssistPreviewBuild (Join-Path $SourceRoot 'preview-build.json')
    $automatic = Enter-AssistOperationLock $root 'Automatic'
    $stage = $null; $serverOperation = $null; $lease = $null; $keepStage = $false
    try {
        $preferencePath = Join-Path $root 'state/preview-updates.json'
        if (-not (Test-AssistPreviewOptIn $preferencePath $installationId)) {
            Write-Host 'Preview setup deferred because automatic previews are not enabled for this installation.'
            return 75
        }
        Assert-AssistModelsOutsideInstallation $root
        $app = Join-Path $root 'app'
        $installedManifest = Join-Path $app 'preview-build.json'
        if (Test-Path -LiteralPath $installedManifest -PathType Leaf) {
            $installedBuild = Read-AssistPreviewBuild $installedManifest
            if ($installedBuild.run_number -ge $build.run_number) {
                Write-Host 'This installation already has the requested preview or a later build.'
                return 0
            }
        }
        $python = Join-Path $root '.venv/Scripts/python.exe'
        Assert-AssistPathAncestors $python
        $null = Get-AssistPython $python
        $oldVersion = Invoke-AssistPreviewPython $python @('-I','-m','osaurus_arm64_assist','--version')
        if ([version]$build.version -lt [version]$oldVersion) { throw 'Preview setup cannot downgrade the helper package version.' }
        foreach ($filename in @('runtime.lock.json','requirements.lock')) {
            $previousLock = [IO.File]::ReadAllText((Join-Path $app $filename)).Replace("`r`n", "`n")
            $nextLock = [IO.File]::ReadAllText((Join-Path $SourceRoot $filename)).Replace("`r`n", "`n")
            if ($previousLock -cne $nextLock) {
                Write-Host "Preview setup needs an interactive upgrade because $filename changed."
                return 76
            }
        }
        $runtimeLock = Read-AssistJson (Join-Path $SourceRoot 'runtime.lock.json')
        Assert-AssistRuntime (Join-Path $root ('runtime/' + $runtimeLock.archive.root)) $runtimeLock
        $shellRegistration = Get-AssistShellRegistration $root
        Assert-AssistShellRegistration $shellRegistration

        # Build both wheels before pausing the watcher or swapping application files.
        $cache = Join-Path $root 'cache'
        Assert-AssistPathAncestors $cache
        # Keep the build paths short for setuptools' nested Windows wheel paths.
        $stage = Join-Path $cache ('preview-setup-' + [guid]::NewGuid().ToString('N').Substring(0,12))
        New-Item -ItemType Directory -Path $stage | Out-Null
        $stagedApp = Join-Path $stage 'new'
        $previousApp = Join-Path $stage 'old'
        $previousSource = Join-Path $stage 'src'
        Copy-AssistApp $stagedApp
        New-Item -ItemType Directory -Path $previousSource | Out-Null
        foreach ($item in @('pyproject.toml','README.md','LICENSE','src')) {
            Copy-Item -LiteralPath (Join-Path $app $item) -Destination $previousSource -Recurse
        }
        $oldWheel = New-AssistPreviewWheel $python $previousSource (Join-Path $stage 'old-whl')
        $newWheel = New-AssistPreviewWheel $python $stagedApp (Join-Path $stage 'new-whl')
        $wheelName = [IO.Path]::GetFileName($newWheel)
        if (-not $wheelName.StartsWith(('osaurus_arm64_assist-' + $build.version + '-'), [StringComparison]::Ordinal)) {
            throw 'The packaged preview version does not match its build manifest.'
        }

        $serverOperation = Enter-AssistOperationLock $root 'Server'
        if (-not (Test-AssistPreviewOptIn $preferencePath $installationId)) {
            Write-Host 'Preview setup deferred because automatic previews were disabled during staging.'
            return 75
        }
        $watcherPath = Join-Path $root 'state/supervisor.json'
        Assert-AssistPathAncestors $watcherPath
        $restartWatcher = Test-Path -LiteralPath $watcherPath -PathType Leaf
        if ($restartWatcher -and -not (Test-AssistSupervisorIdentity (Read-AssistJson $watcherPath) $root)) {
            Write-Host 'Preview setup deferred because the watcher identity could not be verified.'
            return 75
        }
        $configPath = Join-Path $root 'config.json'
        Assert-AssistPathAncestors $configPath
        $config = Read-AssistJson $configPath
        if ($restartWatcher -and $config.PSObject.Properties['auto_start'] -and $config.auto_start -eq $false) {
            Write-Host 'Preview setup deferred because the watcher is being disabled.'
            return 75
        }
        $statePath = Join-Path $root 'state/server.json'
        Assert-AssistPathAncestors $statePath
        if (Test-Path -LiteralPath $statePath -PathType Leaf) {
            $server = Read-AssistJson $statePath
            if (-not $server.PSObject.Properties['automatic_owner_id'] -or $server.automatic_owner_id -cne $installationId -or
                -not (Test-AssistServerIdentity $server.identity $root)) {
                Write-Host 'Preview setup deferred because a server is manually managed or its identity could not be verified.'
                return 75
            }
            $health = Get-AssistHealth ([int]$server.port)
            $process = Get-Process -Id ([int]$server.identity.pid) -ErrorAction SilentlyContinue
            if (-not $health -or $health.service -cne 'osaurus-arm64-assist' -or $health.instance_id -cne $server.instance_id -or
                $health.pid -ne $server.identity.pid -or $server.port -ne $config.port -or
                -not $process -or $process.SessionId -ne (Get-Process -Id $PID).SessionId) {
                Write-Host 'Preview setup deferred because the current server could not be verified.'
                return 75
            }
            $origin = "http://127.0.0.1:$($server.port)"
            $lease = @{token=[guid]::NewGuid().ToString()}
            try {
                $reserved = Invoke-AssistLocalJson -Url "$origin/admin/update/reserve" -Method POST -ApiKey $config.api_key -Body $lease
                if ($reserved.reserved -isnot [bool] -or -not $reserved.reserved) { throw 'Reservation was not granted.' }
            } catch {
                Write-Host 'Preview setup deferred until the managed server is idle.'
                return 75
            }
        } elseif (Get-NetTCPConnection -State Listen -LocalPort $config.port -ErrorAction SilentlyContinue) {
            Write-Host 'Preview setup deferred because the configured port has an untracked listener.'
            return 75
        }

        $movedApp = $false; $changedPackage = $false; $attemptedRestart = $false
        try {
            if ($lease) {
                # The watcher runs Stop.ps1 in another process during graceful shutdown.
                Exit-AssistOperationLock $serverOperation
                $serverOperation = $null
            }
            & (Join-Path $PSScriptRoot 'Stop-AutoStart.ps1') -RootPath $root
            $lease = $null
            if (-not $serverOperation) { $serverOperation = Enter-AssistOperationLock $root 'Server' }
            if ((Test-Path -LiteralPath $statePath) -or
                (Get-NetTCPConnection -State Listen -LocalPort $config.port -ErrorAction SilentlyContinue)) {
                Exit-AssistOperationLock $serverOperation
                $serverOperation = $null
                if ($restartWatcher) { & (Join-Path $app 'scripts/Start-AutoStart.ps1') -RootPath $root }
                Write-Host 'Preview setup deferred because the companion port did not become idle.'
                return 75
            }
            $null = Invoke-AssistPreviewPython $python @('-I','--version')
            [IO.Directory]::Move($app, $previousApp)
            $movedApp = $true
            [IO.Directory]::Move($stagedApp, $app)
            $changedPackage = $true
            Install-AssistPreviewWheel $python $newWheel
            $version = Invoke-AssistPreviewPython $python @('-I','-m','osaurus_arm64_assist','--version')
            if ($version -cne $build.version) { throw 'The installed preview version does not match its manifest.' }
            Register-AssistShellEntries $shellRegistration $version
            Exit-AssistOperationLock $serverOperation
            $serverOperation = $null
            if ($restartWatcher) {
                $attemptedRestart = $true
                & (Join-Path $app 'scripts/Start-AutoStart.ps1') -RootPath $root
            }
        } catch {
            $updateError = $_
            [Console]::Error.WriteLine("Preview update failed: $($updateError.Exception.Message)`n$($updateError.ScriptStackTrace)")
            try {
                if ($attemptedRestart) {
                    & (Join-Path $PSScriptRoot 'Stop-AutoStart.ps1') -RootPath $root
                    $serverOperation = Enter-AssistOperationLock $root 'Server'
                }
                if ($movedApp) {
                    if (Test-Path -LiteralPath $app -PathType Container) { [IO.Directory]::Move($app, $stagedApp) }
                    [IO.Directory]::Move($previousApp, $app)
                }
                if ($changedPackage) {
                    Install-AssistPreviewWheel $python $oldWheel
                    Register-AssistShellEntries $shellRegistration $oldVersion
                }
                if ($serverOperation) {
                    Exit-AssistOperationLock $serverOperation
                    $serverOperation = $null
                }
                if ($restartWatcher) { & (Join-Path $app 'scripts/Start-AutoStart.ps1') -RootPath $root }
            } catch {
                $keepStage = $true
                [Console]::Error.WriteLine("Preview recovery could not complete. Previous setup files remain in $stage. $($_.Exception.Message)`n$($_.ScriptStackTrace)")
            }
            throw $updateError
        }
        Write-Host "Installed preview build $($build.run_number) from $($build.commit)."
        return 0
    } finally {
        try {
            if ($lease) {
                try { $null = Invoke-AssistLocalJson -Url "$origin/admin/update/release" -Method POST -ApiKey $config.api_key -Body $lease }
                catch { Write-Verbose 'The reservation will expire automatically if the listener is still present.' }
            }
            if ($stage -and -not $keepStage -and (Test-Path -LiteralPath $stage -PathType Container)) {
                $checked = [IO.Path]::GetFullPath($stage)
                if (-not $checked.StartsWith($root + '\cache\preview-setup-', [StringComparison]::OrdinalIgnoreCase)) {
                    throw 'Preview cleanup escaped its owned staging directory.'
                }
                Assert-AssistNoReparsePoints $checked
                Remove-Item -LiteralPath $checked -Recurse -Force
            }
        } finally {
            if ($serverOperation) { Exit-AssistOperationLock $serverOperation }
            Exit-AssistOperationLock $automatic
        }
    }
}
