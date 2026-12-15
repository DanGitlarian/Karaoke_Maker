import os
import sys
import subprocess
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "scripts"))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import km_config  # noqa: E402  (also puts tools/ + bundled ffmpeg on PATH)


class ScriptRunner:
    def __init__(self, scripts_dir=None):
        self.scripts_dir = scripts_dir or SCRIPTS_DIR
        # Always the project venv (has whisperx, torch, yt-dlp...). The system
        # Python usually lacks these, which made Transcribe/Align fail.
        self.python_exe = km_config.python_exe()

    # ------------------------------------------------------------ scripts
    def run_script_async(self, script_name, args=None, log_callback=None, completion_callback=None):
        """Runs a script from ..\\scripts in a background thread."""
        script_path = os.path.join(self.scripts_dir, script_name)
        if not os.path.exists(script_path):
            if log_callback:
                log_callback(f"❌ Error: Script not found at {script_path}\n")
            if completion_callback:
                completion_callback(False)
            return

        cmd = [self.python_exe, "-u", script_path] + [str(a) for a in (args or [])]
        self.run_command_async(cmd, label=script_name, log_callback=log_callback,
                               completion_callback=completion_callback)

    # ------------------------------------------------------------ any command
    def run_command_async(self, cmd, label=None, log_callback=None, completion_callback=None, cwd=None):
        threading.Thread(
            target=self._worker,
            args=(cmd, label or os.path.basename(str(cmd[0])), log_callback, completion_callback, cwd),
            daemon=True,
        ).start()

    def run_command(self, cmd, log_callback=None, cwd=None):
        """Blocking version (call from a worker thread). Returns exit code."""
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            cwd=cwd or self.scripts_dir,
            env=env,
            creationflags=flags,
        )
        for line in iter(process.stdout.readline, ''):
            if log_callback:
                log_callback(line)
        process.stdout.close()
        return process.wait()

    def _worker(self, cmd, label, log_callback, completion_callback, cwd):
        if log_callback:
            log_callback(f"🚀 Running: {label}...\n")
        try:
            return_code = self.run_command(cmd, log_callback=log_callback, cwd=cwd)
            success = (return_code == 0)
            if log_callback:
                log_callback(f"✅ Finished: {label}\n\n" if success
                             else f"❌ Failed ({return_code}): {label}\n\n")
        except Exception as e:
            success = False
            if log_callback:
                log_callback(f"❌ Exception running {label}: {e}\n\n")
        if completion_callback:
            completion_callback(success)
