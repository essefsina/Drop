"""Drop Builder — graphical front end for build.bat's steps.

Double-click build_gui.pyw on the Windows PC. It runs the same five steps
as build.bat (deps, version files, PyInstaller exe, Inno Setup installer,
stub installer) behind a window with a Build button, a live log, and
per-step status — no terminal window.

Stdlib only (tkinter + subprocess). Run from the repo root (the folder
that holds dropit.py, build.bat, dropit.iss).
"""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

ROOT = os.path.dirname(os.path.abspath(__file__))


def _read_version():
    try:
        with open(os.path.join(ROOT, "dropit.py"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("VERSION"):
                    return line.split("=", 1)[1].strip().strip("\"'")
    except OSError:
        pass
    return "?"


def _rapidocr_dir():
    out = subprocess.run(
        [sys.executable, "-c",
         "import rapidocr_onnxruntime, os; "
         "print(os.path.dirname(rapidocr_onnxruntime.__file__))"],
        capture_output=True, text=True, cwd=ROOT)
    return out.stdout.strip()


def _iscc_path():
    p = os.path.join(os.environ.get("ProgramFiles(x86)", ""),
                     "Inno Setup 6", "ISCC.exe")
    return p if os.path.isfile(p) else None


def _pyinstaller_on_path():
    for d in os.environ.get("PATH", "").split(os.pathsep):
        if os.path.isfile(os.path.join(d, "pyinstaller.exe")):
            return True
    return False


class Builder(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Drop Builder")
        self.resizable(False, False)
        self.version = _read_version()
        self.iscc = _iscc_path()
        self.log_q = queue.Queue()
        self.running = False
        self._build_ui()
        self.after(100, self._drain_log)

    # -- UI ---------------------------------------------------------------
    def _build_ui(self):
        top = ttk.Frame(self, padding=12)
        top.pack(fill=tk.BOTH, expand=True)

        ttk.Label(top, text="Drop Builder",
                  font=("Segoe UI", 14, "bold")).pack(anchor=tk.W)
        ttk.Label(top, text="Version " + self.version,
                  foreground="gray").pack(anchor=tk.W, pady=(0, 6))

        req = ("Inno Setup 6: " + ("found" if self.iscc else "NOT FOUND — installer step will be skipped")
               + "  |  PyInstaller: " + ("found" if _pyinstaller_on_path() else "not on PATH"))
        ttk.Label(top, text=req, wraplength=460,
                  foreground="green" if self.iscc else "red").pack(anchor=tk.W, pady=(0, 8))

        self.step_labels = {}
        steps = ["Install Python deps", "Generate version files",
                 "Build DropIt.exe", "Build DropIt-Setup.exe",
                 "Build stub installer"]
        for name in steps:
            row = ttk.Frame(top)
            row.pack(fill=tk.X, pady=1)
            dot = ttk.Label(row, text="○", width=2)
            dot.pack(side=tk.LEFT)
            ttk.Label(row, text=name).pack(side=tk.LEFT)
            st = ttk.Label(row, text="waiting", foreground="gray")
            st.pack(side=tk.RIGHT)
            self.step_labels[name] = (dot, st)

        self.progress = ttk.Progressbar(top, length=460, mode="determinate",
                                        maximum=5)
        self.progress.pack(fill=tk.X, pady=(10, 4))

        self.log = scrolledtext.ScrolledText(top, width=62, height=14,
                                             state=tk.DISABLED,
                                             font=("Consolas", 9))
        self.log.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        btns = ttk.Frame(top)
        btns.pack(fill=tk.X)
        self.build_btn = ttk.Button(btns, text="Build",
                                    command=self._start_build)
        self.build_btn.pack(side=tk.LEFT)
        self.open_btn = ttk.Button(btns, text="Open installer folder",
                                   command=self._open_folder, state=tk.DISABLED)
        self.open_btn.pack(side=tk.LEFT, padx=(6, 0))
        self.run_btn = ttk.Button(btns, text="Run installer",
                                  command=self._run_installer, state=tk.DISABLED)
        self.run_btn.pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(btns, text="Close",
                   command=self.destroy).pack(side=tk.RIGHT)

    # -- logging ------------------------------------------------------------
    def _log(self, text):
        self.log_q.put(text)

    def _drain_log(self):
        try:
            while True:
                text = self.log_q.get_nowait()
                self.log.configure(state=tk.NORMAL)
                self.log.insert(tk.END, text + "\n")
                self.log.see(tk.END)
                self.log.configure(state=tk.DISABLED)
        except queue.Empty:
            pass
        self.after(100, self._drain_log)

    def _set_step(self, name, state):
        dot, st = self.step_labels[name]
        marks = {"waiting": ("○", "gray"), "running": ("●", "blue"),
                 "done": ("✓", "green"), "failed": ("✗", "red"),
                 "skipped": ("–", "gray")}
        mark, color = marks[state]
        dot.configure(text=mark, foreground=color)
        st.configure(text=state, foreground=color)

    # -- build --------------------------------------------------------------
    def _start_build(self):
        if self.running:
            return
        self.running = True
        self.build_btn.configure(state=tk.DISABLED)
        self.open_btn.configure(state=tk.DISABLED)
        self.run_btn.configure(state=tk.DISABLED)
        for name in self.step_labels:
            self._set_step(name, "waiting")
        self.progress.configure(value=0)
        threading.Thread(target=self._run_steps, daemon=True).start()

    def _run_cmd(self, cmd, step_name):
        self._log("$ " + " ".join(cmd))
        proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                bufsize=1)
        for line in proc.stdout:
            self._log(line.rstrip())
        proc.wait()
        return proc.returncode

    def _run_steps(self):
        try:
            self._do_steps()
        except Exception as exc:  # noqa: BLE001 - show it in the log
            self._log("ERROR: " + str(exc))
        self.running = False
        self.after(0, lambda: self.build_btn.configure(state=tk.NORMAL))

    def _do_steps(self):
        # 1. deps
        self.after(0, lambda: self._set_step("Install Python deps", "running"))
        if self._run_cmd([sys.executable, "-m", "pip", "install", "-r",
                          "requirements.txt"], "deps") != 0:
            return self._fail("Install Python deps")
        self.after(0, lambda: self._set_step("Install Python deps", "done"))
        self.after(0, lambda: self.progress.configure(value=1))

        # 2. version files
        self.after(0, lambda: self._set_step("Generate version files", "running"))
        if self._run_cmd([sys.executable, "make_version_files.py"],
                         "version") != 0:
            return self._fail("Generate version files")
        self.after(0, lambda: self._set_step("Generate version files", "done"))
        self.after(0, lambda: self.progress.configure(value=2))

        # 3. PyInstaller exe
        self.after(0, lambda: self._set_step("Build DropIt.exe", "running"))
        rapid = _rapidocr_dir()
        exe_cmd = ["pyinstaller", "--noconfirm", "--onefile", "--windowed",
                   "--name", "DropIt", "--icon", "icon.ico",
                   "--version-file", "file_version_info.txt",
                   "--add-data", "icon.png;.", "--add-data", "logo.png;.",
                   "--add-data", "sounds;sounds",
                   "--add-data", "ai_model;ai_model",
                   "--add-data", "fonts;fonts",
                   "--add-data", rapid + ";rapidocr_onnxruntime", "app.py"]
        if self._run_cmd(exe_cmd, "exe") != 0:
            return self._fail("Build DropIt.exe")
        self.after(0, lambda: self._set_step("Build DropIt.exe", "done"))
        self.after(0, lambda: self.progress.configure(value=3))

        # 4. Inno Setup installer (needs ISCC; mirrors build.bat: without
        # it the installer and stub are both skipped)
        if not self.iscc:
            self._log("NOTE: Inno Setup 6 not found — skipping installer and stub.")
            self._log("Install it from https://jrsoftware.org/isdl.php "
                      "then run the build again.")
            self.after(0, lambda: self._set_step("Build DropIt-Setup.exe", "skipped"))
            self.after(0, lambda: self._set_step("Build stub installer", "skipped"))
            self.after(0, lambda: self.progress.configure(value=5))
            self._log("Done — app exe is at dist\\DropIt.exe")
            return
        self.after(0, lambda: self._set_step("Build DropIt-Setup.exe", "running"))
        if self._run_cmd([self.iscc, "dropit.iss"], "installer") != 0:
            return self._fail("Build DropIt-Setup.exe")
        self.after(0, lambda: self._set_step("Build DropIt-Setup.exe", "done"))
        self.after(0, lambda: self.progress.configure(value=4))

        # 5. stub installer
        chk = subprocess.run([sys.executable, "check_stub_url.py"], cwd=ROOT)
        if chk.returncode != 0:
            self._log("Skipped the stub: DOWNLOAD_URL in stub.py is still "
                      "a placeholder.")
            self.after(0, lambda: self._set_step("Build stub installer", "skipped"))
        else:
            self.after(0, lambda: self._set_step("Build stub installer", "running"))
            stub_cmd = ["pyinstaller", "--noconfirm", "--onefile", "--windowed",
                        "--name", "DropItInstaller", "--icon", "icon.ico",
                        "--add-data", "icon.ico;.", "stub.py"]
            if self._run_cmd(stub_cmd, "stub") != 0:
                return self._fail("Build stub installer")
            self.after(0, lambda: self._set_step("Build stub installer", "done"))
        self.after(0, lambda: self.progress.configure(value=5))
        self._log("Done.")
        self._log("Installer: dist-installer\\DropIt-Setup.exe")
        self._log("Stub: dist\\DropItInstaller.exe")
        self.after(0, lambda: self.open_btn.configure(state=tk.NORMAL))
        self.after(0, lambda: self.run_btn.configure(state=tk.NORMAL))

    def _fail(self, step_name):
        self._log("BUILD FAILED at: " + step_name)
        self.after(0, lambda: self._set_step(step_name, "failed"))
        self.after(0, lambda: messagebox.showerror(
            "Drop Builder", "Build failed at: " + step_name +
            "\nSee the log for details."))

    # -- buttons ------------------------------------------------------------
    def _open_folder(self):
        folder = os.path.join(ROOT, "dist-installer")
        if os.path.isdir(folder):
            os.startfile(folder)

    def _run_installer(self):
        setup = os.path.join(ROOT, "dist-installer", "DropIt-Setup.exe")
        if os.path.isfile(setup):
            os.startfile(setup)
        else:
            messagebox.showinfo("Drop Builder",
                                "No installer yet — run the build first.")


if __name__ == "__main__":
    Builder().mainloop()
