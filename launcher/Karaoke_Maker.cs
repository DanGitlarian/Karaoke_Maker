// Karaoke_Maker.exe: starts the applet without a console window. Build it with launcher\build.bat.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Karaoke Maker")]
[assembly: AssemblyProduct("Karaoke Maker")]
[assembly: AssemblyVersion("1.0.0.0")]

static class Launcher
{
    const string Name = "Karaoke Maker";

    [STAThread]
    static int Main()
    {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string app = Path.Combine(root, "applet", "main.py");
        string python = Path.Combine(root, "venv_whisperx", "Scripts", "python.exe");

        if (!File.Exists(app))
        {
            Error("Karaoke_Maker.exe must stay in the Karaoke Maker folder.\n\nTo start it from the desktop, make a shortcut to it.");
            return 1;
        }
        if (!File.Exists(python))
        {
            if (MessageBox.Show("Karaoke Maker is not installed yet. Install it now?\n\nYou can choose Full or Light in the next window.",
                                Name, MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes)
                Process.Start(new ProcessStartInfo(Path.Combine(root, "install.bat")) { WorkingDirectory = root, UseShellExecute = true });
            return 1;
        }
        Directory.CreateDirectory(Path.Combine(root, "Songs", "input"));

        var last = new Queue<string>();     // what Python said last, in case it fails
        DataReceivedEventHandler keep = (s, e) =>
        {
            if (e.Data == null) return;
            lock (last) { last.Enqueue(e.Data); if (last.Count > 12) last.Dequeue(); }
        };
        var start = new ProcessStartInfo(python, "-u \"" + app + "\"")
        {
            WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = System.Text.Encoding.UTF8, StandardErrorEncoding = System.Text.Encoding.UTF8,
        };
        start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
        try
        {
            using (var p = Process.Start(start))
            {
                p.OutputDataReceived += keep;
                p.ErrorDataReceived += keep;
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                p.WaitForExit();
                if (p.ExitCode != 0)
                    Error("Karaoke Maker closed with an error:\n\n" + string.Join("\n", last.ToArray()));
                return p.ExitCode;
            }
        }
        catch (Exception e)
        {
            Error("Karaoke Maker could not start:\n\n" + e.Message);
            return 1;
        }
    }

    static void Error(string text)
    {
        MessageBox.Show(text, Name, MessageBoxButtons.OK, MessageBoxIcon.Error);
    }
}
