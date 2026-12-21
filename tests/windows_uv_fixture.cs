// Offline native boundary fixture, compiled only by the Windows tests with built-in .NET.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;

class OfflineUv {
    [DllImport("kernel32.dll")]
    static extern IntPtr GetConsoleWindow();
    static string Python = @"__PYTHON__";
    static string Log = @"__LOG__";

    static string Quote(string value) {
        value = Regex.Replace(value, "(\\\\*)\"", "$1$1\\\"");
        return "\"" + Regex.Replace(value, "(\\\\+)$", "$1$1") + "\"";
    }

    static int Child(string[] args) {
        var start = new ProcessStartInfo(Python);
        start.UseShellExecute = false;
        start.Arguments = String.Join(" ", Array.ConvertAll(args, Quote));
        using (var child = Process.Start(start)) { child.WaitForExit(); return child.ExitCode; }
    }

    static int Main(string[] args) {
        string self = Assembly.GetExecutingAssembly().Location;
        if (Path.GetFileName(self) == "openai-tools.exe") {
            if (Array.IndexOf(args, "--fixture-console") >= 0) {
                Console.WriteLine(GetConsoleWindow() == IntPtr.Zero ? "console=absent" : "console=present");
                Console.Error.WriteLine("synthetic-console-stderr");
                return 37;
            }
            if (args.Length == 1 && args[0] == "--fixture-stdin") {
                Console.Error.Write("synthetic-input-prompt:");
                bool received = Console.ReadLine() == "synthetic-private-input";
                Console.WriteLine(received ? "input_received" : "input_missing");
                return received ? 0 : 94;
            }
            File.AppendAllText(Log + ".argv", String.Join("|", Array.ConvertAll(args,
                value => Convert.ToBase64String(System.Text.Encoding.UTF8.GetBytes(value)))) + "\n");
            var command = new string[args.Length + 3];
            command[0] = "-I"; command[1] = "-m"; command[2] = "openai_tools.cli";
            Array.Copy(args, 0, command, 3, args.Length);
            return Child(command);
        }
        // Only synthetic sentinels are used. Fail without logging any environment content.
        if (Environment.GetEnvironmentVariable("OPENAI_API_KEY") != null ||
            Environment.GetEnvironmentVariable("UV_INDEX_URL") != null ||
            Environment.GetEnvironmentVariable("PYTHONPATH") != null ||
            Environment.GetEnvironmentVariable("UV_PYTHON_INSTALL_REGISTRY") != "0" ||
            Environment.GetEnvironmentVariable("UV_PYTHON_INSTALL_BIN") != "false" ||
            Environment.GetEnvironmentVariable("SYSTEMROOT") == null) { return 91; }
        File.AppendAllText(Log, String.Join("|", Array.ConvertAll(args,
            value => Convert.ToBase64String(System.Text.Encoding.UTF8.GetBytes(value)))) + "\n");
        if (args[0] == "run") {
            int index = Array.IndexOf(args, "python");
            if (index < 0 || args[index + 1] != "-I") { return 92; }
            var command = new string[args.Length - index - 1];
            Array.Copy(args, index + 1, command, 0, command.Length);
            return Child(command);
        }
        if (Array.IndexOf(args, "venv") >= 0) {
            string scripts = Path.Combine(args[args.Length - 1], "Scripts");
            Directory.CreateDirectory(scripts);
            File.Copy(self, Path.Combine(scripts, "openai-tools.exe"));
            File.WriteAllText(Path.Combine(scripts, "python.exe"), "offline fixture only");
            return 0;
        }
        if (Array.IndexOf(args, "pip") >= 0 && Array.IndexOf(args, "install") >= 0) { return 0; }
        return 93;
    }
}
