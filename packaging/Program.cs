using System.Diagnostics;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;

internal static class Program
{
    private const string PayloadName = "OsaurusArm64Assist.Installer.Payload.zip";

    private static int Main(string[] arguments)
    {
        if (arguments is ["--help"] or ["-h"] or ["/?"])
        {
            PrintUsage();
            return 0;
        }

        bool verifyOnly = arguments is ["--verify-payload"];
        bool licensesOnly = arguments is ["--licenses"];
        bool previewUpdate = false;
        string? pythonPath = null;
        string? rootPath = null;
        if (!verifyOnly && !licensesOnly)
        {
            for (int index = 0; index < arguments.Length; index++)
            {
                string option = arguments[index];
                if (option == "--preview-update" && !previewUpdate)
                {
                    previewUpdate = true;
                    continue;
                }
                if (index + 1 >= arguments.Length || string.IsNullOrWhiteSpace(arguments[index + 1]))
                {
                    PrintUsage();
                    return 2;
                }
                string value = arguments[++index];
                if (option == "--python" && pythonPath is null)
                {
                    pythonPath = value;
                }
                else if (option == "--root" && rootPath is null)
                {
                    rootPath = value;
                }
                else
                {
                    PrintUsage();
                    return 2;
                }
            }
        }
        if (previewUpdate && (rootPath is null || pythonPath is not null))
        {
            Console.Error.WriteLine("A preview update requires an existing --root and uses its installed Python environment.");
            return 2;
        }

        bool install = !verifyOnly && !licensesOnly;
        bool interactive = install && !previewUpdate && !Console.IsInputRedirected;
        try
        {
            if (!OperatingSystem.IsWindows() || RuntimeInformation.OSArchitecture != Architecture.Arm64 ||
                RuntimeInformation.ProcessArchitecture != Architecture.Arm64)
            {
                throw new PlatformNotSupportedException("This installer requires Windows on ARM64.");
            }

            using Stream payload = Assembly.GetExecutingAssembly().GetManifestResourceStream(PayloadName)
                ?? throw new InvalidDataException("The installer payload is missing.");
            using var archive = new ZipArchive(payload, ZipArchiveMode.Read);
            if (licensesOnly)
            {
                PrintLicenses(archive);
                return 0;
            }

            string? version = Assembly.GetExecutingAssembly()
                .GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion;
            if (install)
            {
                Console.WriteLine($"Osaurus ARM64 Assist {version}");
                Console.WriteLine("Install or update the NPU Hybrid helper for the current Windows user.");
                Console.WriteLine("Install Osaurus for Windows and native ARM64 Python 3.11 or newer before setup.");
                Console.WriteLine("Setup uses the internet for Python dependencies and the pinned Qualcomm runtime.");
                if (interactive)
                {
                    Console.Write("Press Enter to continue, or Ctrl+C to cancel. ");
                    Console.ReadLine();
                }
            }

            string stagingDirectory = Directory.CreateTempSubdirectory("osaurus-assist-").FullName;
            try
            {
                archive.ExtractToDirectory(stagingDirectory);
                CheckPayload(stagingDirectory);
                int status = RunPowerShell(stagingDirectory, verifyOnly, previewUpdate, pythonPath, rootPath);
                if (previewUpdate && status == 75)
                {
                    Console.WriteLine("Preview setup deferred.");
                }
                else if (previewUpdate && status == 76)
                {
                    Console.WriteLine("Preview setup needs an interactive upgrade.");
                }
                else if (status != 0)
                {
                    Console.Error.WriteLine(verifyOnly
                        ? $"Payload verification failed (PowerShell exit code {status})."
                        : $"Setup stopped (PowerShell exit code {status}). Address the error above and run setup again.");
                }
                else if (verifyOnly)
                {
                    Console.WriteLine($"Verified Windows ARM64 installer payload for {version}.");
                }
                else
                {
                    Console.WriteLine("Setup complete. Download Raptor Q6_K in Osaurus if needed, then select it under NPU Hybrid.");
                    Console.WriteLine("The NPU Hybrid icon may be under the Windows notification area's overflow arrow.");
                }
                return status;
            }
            finally
            {
                try
                {
                    Directory.Delete(stagingDirectory, recursive: true);
                }
                catch (IOException error)
                {
                    Console.Error.WriteLine($"Could not remove temporary setup files at {stagingDirectory}: {error.Message}");
                }
                catch (UnauthorizedAccessException error)
                {
                    Console.Error.WriteLine($"Could not remove temporary setup files at {stagingDirectory}: {error.Message}");
                }
            }
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.Message);
            return 1;
        }
        finally
        {
            if (interactive)
            {
                Console.Write("Press Enter to close setup. ");
                Console.ReadLine();
            }
        }
    }

    private static void PrintUsage()
    {
        Console.WriteLine("Run this executable to install or update Osaurus ARM64 Assist for the current user.");
        Console.WriteLine("Command-line options");
        Console.WriteLine("  --python <path>      Use a specific native ARM64 Python executable.");
        Console.WriteLine("  --root <path>        Update an existing helper installation at this path.");
        Console.WriteLine("  --preview-update     Update an opted-in installation at --root without a setup prompt.");
        Console.WriteLine("  --verify-payload     Verify the packaged files without running setup.");
        Console.WriteLine("  --licenses           Show the packaged license and third-party notices.");
    }

    private static void PrintLicenses(ZipArchive archive)
    {
        foreach (string name in new[] { "LICENSE", "THIRD_PARTY_NOTICES.md", "dotnet/LICENSE.TXT", "dotnet/THIRD-PARTY-NOTICES.TXT" })
        {
            var entry = archive.GetEntry(name) ?? throw new InvalidDataException($"Missing {name} in the installer.");
            using var reader = new StreamReader(entry.Open());
            Console.WriteLine(reader.ReadToEnd());
        }
    }

    private static void CheckPayload(string stagingDirectory)
    {
        foreach (string file in new[]
        {
            "Invoke-Installer.ps1", "scripts/Install.ps1", "scripts/Install-Preview.ps1", "scripts/Connect-Osaurus.ps1",
            "scripts/ShellRegistration.ps1", "scripts/Start-AutoStart.ps1", "scripts/Uninstall.ps1",
            "assets/OsaurusArm64Assist.ico",
            "src/osaurus_arm64_assist/tray.py", "src/osaurus_arm64_assist/updates.py",
            "pyproject.toml", "requirements.lock", "runtime.lock.json",
            "LICENSE", "dotnet/LICENSE.TXT", "dotnet/THIRD-PARTY-NOTICES.TXT"
        })
        {
            if (!File.Exists(Path.Combine(stagingDirectory, file)))
            {
                throw new InvalidDataException($"Missing {file} in the installer.");
            }
        }
    }

    private static int RunPowerShell(string stagingDirectory, bool verifyOnly, bool previewUpdate, string? pythonPath, string? rootPath)
    {
        // The native system PowerShell is available on Windows without a separate install.
        // Setting a policy for this process leaves user and machine policies untouched.
        var start = new ProcessStartInfo
        {
            FileName = Path.Combine(Environment.SystemDirectory, "WindowsPowerShell", "v1.0", "powershell.exe"),
            // Osaurus can be launched by setup and remain open after the payload is removed.
            WorkingDirectory = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            UseShellExecute = false,
            CreateNoWindow = previewUpdate,
            RedirectStandardOutput = previewUpdate,
            RedirectStandardError = previewUpdate,
        };
        // Let Windows PowerShell build its own module paths when setup is launched from PowerShell 7.
        start.Environment.Remove("PSModulePath");
        foreach (string argument in new[]
        {
            "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
            Path.Combine(stagingDirectory, "Invoke-Installer.ps1")
        })
        {
            start.ArgumentList.Add(argument);
        }
        if (verifyOnly)
        {
            start.ArgumentList.Add("-VerifyPayload");
        }
        if (previewUpdate)
        {
            start.ArgumentList.Add("-PreviewUpdate");
        }
        if (pythonPath is not null)
        {
            start.ArgumentList.Add("-PythonPath");
            start.ArgumentList.Add(Path.GetFullPath(pythonPath));
        }
        if (rootPath is not null)
        {
            start.ArgumentList.Add("-RootPath");
            start.ArgumentList.Add(Path.GetFullPath(rootPath));
        }

        using var process = Process.Start(start) ?? throw new InvalidOperationException("Windows PowerShell did not start.");
        if (previewUpdate)
        {
            // A windowless setup needs explicit pipes to deliver both streams to the updater's log.
            // Start both copies before waiting so neither pipe can block PowerShell.
            using Stream standardOutput = Console.OpenStandardOutput();
            using Stream standardError = Console.OpenStandardError();
            Task output = process.StandardOutput.BaseStream.CopyToAsync(standardOutput);
            Task error = process.StandardError.BaseStream.CopyToAsync(standardError);
            Task.WhenAll(process.WaitForExitAsync(), output, error).GetAwaiter().GetResult();
        }
        else
        {
            process.WaitForExit();
        }
        return process.ExitCode;
    }
}
