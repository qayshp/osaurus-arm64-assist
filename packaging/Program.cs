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
        string? pythonPath = arguments is ["--python", var selectedPython] ? selectedPython : null;
        if (arguments.Length > 0 && !verifyOnly && !licensesOnly && pythonPath is null)
        {
            PrintUsage();
            return 2;
        }

        bool install = !verifyOnly && !licensesOnly;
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
                if (!Console.IsInputRedirected)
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
                int status = RunPowerShell(stagingDirectory, verifyOnly, pythonPath);
                if (status != 0)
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
            if (install && !Console.IsInputRedirected)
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
            "Invoke-Installer.ps1", "scripts/Install.ps1", "scripts/Connect-Osaurus.ps1",
            "src/osaurus_arm64_assist/tray.py", "pyproject.toml", "requirements.lock", "runtime.lock.json",
            "LICENSE", "dotnet/LICENSE.TXT", "dotnet/THIRD-PARTY-NOTICES.TXT"
        })
        {
            if (!File.Exists(Path.Combine(stagingDirectory, file)))
            {
                throw new InvalidDataException($"Missing {file} in the installer.");
            }
        }
    }

    private static int RunPowerShell(string stagingDirectory, bool verifyOnly, string? pythonPath)
    {
        // The native system PowerShell is available on Windows without a separate install.
        // Setting a policy for this process leaves user and machine policies untouched.
        var start = new ProcessStartInfo
        {
            FileName = Path.Combine(Environment.SystemDirectory, "WindowsPowerShell", "v1.0", "powershell.exe"),
            // Osaurus can be launched by setup and remain open after the payload is removed.
            WorkingDirectory = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            UseShellExecute = false,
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
        if (pythonPath is not null)
        {
            start.ArgumentList.Add("-PythonPath");
            start.ArgumentList.Add(Path.GetFullPath(pythonPath));
        }

        using var process = Process.Start(start) ?? throw new InvalidOperationException("Windows PowerShell did not start.");
        process.WaitForExit();
        return process.ExitCode;
    }
}
