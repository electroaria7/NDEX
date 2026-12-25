"""Shared settings dialog. No photo directories are opened during maintenance."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import webbrowser

from ndex_launcher import maintenance
from ndex_common.version import NDEX_VERSION
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ndex_common import crashlog, nvidia, osenv, performance, preview_cache, settings
from ndex_common.i18n import _, configured_language


DEVICE_NAMES = {"CPU": "CPU", "GPU": "Intel GPU", "CUDA": "NVIDIA CUDA"}


def describe_check(report):
    """One or two lines for the result of maintenance.check_device."""
    if "exit" in report:
        return _("The test stopped unexpectedly (exit code {code}). Choose CPU only.").format(code=report["exit"])
    if "error" in report:
        return _("Test failed · {reason}").format(reason=report["error"])
    device = report.get("device", "")
    name = DEVICE_NAMES.get(device, device)
    if not report["ok"]:
        return _("{device}: results differ from the CPU by up to {difference} levels. Choose CPU only.").format(
            device=name, difference=report.get("difference", "?"))
    if device == "CPU":
        text = _("CPU: OK · test frame {seconds:.2f} s").format(seconds=report.get("seconds", 0))
    else:
        text = _("{device}: OK · test frame {seconds:.2f} s, CPU {cpu:.2f} s").format(
            device=name, seconds=report.get("seconds", 0), cpu=report.get("cpu_seconds", 0))
    skipped = [str(item).split(":")[0] for item in report.get("skipped", ())]
    if skipped:
        text += "\n" + _("Not available: {devices}").format(
            devices=", ".join(DEVICE_NAMES.get(item, item) for item in skipped))
    return text


class Preferences(tk.Toplevel):
    def __init__(self, parent, saved):
        super().__init__(parent)
        self.withdraw()
        self.title(_("NDEX settings"))
        self.transient(parent)
        self.saved = saved
        self.inputs = {}
        self.values = performance.preferences()
        self.cpus = os.cpu_count() or 1
        self.ram = performance.physical_memory()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cache")
        self.pending = None
        self.parent_choice = preview_cache.parent_choice()
        self.cache_path = preview_cache.location(self.parent_choice)
        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        book = ttk.Notebook(body)
        book.pack(fill="both", expand=True)
        general = ttk.Frame(book, padding=16)
        storage = ttk.Frame(book, padding=16)
        book.add(general, text=_("Language and performance"))
        book.add(storage, text=_("Storage and diagnostics"))
        tools = ttk.Frame(book, padding=16)
        book.add(tools, text=_("Backup and updates"))
        ttk.Label(tools, text=_("Language, performance and RAW/Frame presets"), wraplength=410).pack(anchor="w")
        ttk.Button(tools, text=_("Back up settings…"), command=self.backup).pack(anchor="w", pady=8)
        ttk.Button(tools, text=_("Restore settings…"), command=self.restore).pack(anchor="w")
        ttk.Separator(tools).pack(fill="x", pady=18)
        ttk.Label(tools, text="NDEX " + NDEX_VERSION).pack(anchor="w")
        self.check = ttk.Button(tools, text=_("Check GitHub for updates"), command=self.check_updates)
        self.check.pack(anchor="w", pady=8)
        self.gpu_status = ttk.Label(general, wraplength=430, text="NVIDIA CUDA …")
        self.gpu_future = self.worker.submit(nvidia.best_device)
        self.gpu_poll = self.after(100, self.poll_gpu)
        self.update_poll = None
        self.modes = dict(zip(performance.MODES, (_("Auto"), _("Power saving"), _("Balanced"), _("High performance"))))
        self.combo(general, _("Language"), "language", dict(parent._language_choices()))
        self.combo(general, _("Performance mode"), "mode", self.modes)
        self.combo(general, _("AI denoise device"), "device",
                   {"auto": _("Auto · GPU then CPU"), "CPU": _("CPU only"),
                    "GPU": "Intel GPU · OpenVINO", "CUDA": "NVIDIA · CUDA"})
        self.combo(general, _("RAW processing threads"), "threads", self.options("threads", ""))
        self.combo(general, _("Preview long edge"), "edge", self.options("edge", " px"))
        self.combo(general, _("Thumbnail memory per app"), "memory", self.options("memory", " MiB"))
        self.prefetch = tk.BooleanVar(self)
        self.fine = tk.BooleanVar(self)
        ttk.Checkbutton(general, text=_("High quality thumbnails"), variable=self.fine).grid(
            row=6, column=0, sticky="w", pady=8)
        ttk.Checkbutton(general, text=_("Preload nearby thumbnails"), variable=self.prefetch).grid(
            row=6, column=1, sticky="w", pady=8)
        self.summary = ttk.Label(general, wraplength=430, justify="left")
        self.summary.grid(row=7, columnspan=2, sticky="w", pady=6)
        ttk.Label(general, wraplength=430, justify="left", text=_(
            "Preview size affects RAW and Frame. Export resolution is unchanged. "
            "Reopen other apps to use the new settings.")).grid(row=8, columnspan=2, sticky="w")
        self.gpu_status.grid(row=9, columnspan=2, sticky="w", pady=(6, 0))
        self.test = ttk.Button(general, text=_("Test AI denoise device"), command=self.test_device)
        self.test.grid(row=10, column=0, sticky="w", pady=(8, 0))
        self.test_result = ttk.Label(general, wraplength=430, justify="left")
        self.test_result.grid(row=11, columnspan=2, sticky="w", pady=(4, 0))
        self.test_poll = self.test_process = None
        self.combo(storage, _("Frame disk cache limit"), "disk", self.options("disk", " GiB"))
        info = ttk.Frame(storage)
        info.grid(row=1, columnspan=2, sticky="ew")
        self.usage = ttk.Label(info, text=_("Checking cache…"), wraplength=430)
        self.usage.pack(anchor="w", pady=(10, 4))
        self.path_label = ttk.Label(info, text=str(self.cache_path), wraplength=430)
        self.path_label.pack(anchor="w")
        row = ttk.Frame(info)
        row.pack(anchor="w", pady=8)
        self.choose = ttk.Button(row, text=_("Choose Folder…"), command=self.choose_cache)
        self.choose.pack(side="left")
        self.reset = ttk.Button(row, text=_("Default"), command=lambda: self.set_cache(""))
        self.reset.pack(side="left", padx=6)
        self.clear = ttk.Button(row, text=_("Clear Frame cache…"), command=self.clear_cache)
        self.clear.pack(side="left")
        ttk.Label(info, wraplength=430, text=_("Changing the cache folder keeps the old files in place.")).pack(anchor="w")
        ttk.Separator(info).pack(fill="x", pady=10)
        ttk.Label(info, text=_("{count} logical CPUs · {ram} MiB RAM").format(
            count=self.cpus, ram=self.ram or "?")).pack(anchor="w")
        ttk.Button(info, text=_("Open log folder"), command=self.open_logs).pack(anchor="w", pady=8)
        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=_("Reset performance"), command=lambda: self.fill(performance.DEFAULTS)).pack(side="left")
        ttk.Button(buttons, text=_("Save"), command=self.save, style="Accent.TButton").pack(side="right")
        ttk.Button(buttons, text=_("Cancel"), command=self.destroy).pack(side="right", padx=8)
        self.fill(self.values)
        self.bind("<Escape>", lambda event: self.destroy())
        self.update_idletasks()
        self.geometry("+%d+%d" % (max(0, parent.winfo_rootx() + (parent.winfo_width()-self.winfo_reqwidth())//2),
                                   max(0, parent.winfo_rooty() + (parent.winfo_height()-self.winfo_reqheight())//2)))
        self.deiconify()
        self.grab_set()
        self.measure()

    @staticmethod
    def options(key, suffix):
        return {v: f"{v}{suffix}" if v else _("Auto") for v in performance.OPTIONS[key]}

    def combo(self, parent, label, key, choices):
        row = parent.grid_size()[1]
        parent.columnconfigure(1, weight=1)
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 16), pady=5)
        box = ttk.Combobox(parent, state="readonly", values=list(choices.values()), width=24)
        box.grid(row=row, column=1, sticky="ew", pady=5)
        box.bind("<<ComboboxSelected>>", self.update_summary)
        self.inputs[key] = (box, list(choices))
        if key == "language":
            codes = self.inputs[key][1]
            saved = configured_language()
            box.current(codes.index(saved) if saved in codes else 0)

    def fill(self, values):
        for key, (widget, choices) in self.inputs.items():
            if key != "language":
                widget.current(choices.index(values[key]))
        self.prefetch.set(values["prefetch"])
        self.fine.set(values["fine"])
        self.update_summary()

    def read(self):
        values = {k: choices[box.current()] for k, (box, choices) in self.inputs.items()}
        language = values.pop("language")
        return language, dict(values, prefetch=self.prefetch.get(), fine=self.fine.get())

    def update_summary(self, event=None):
        profile = performance.resolve(self.read()[1], self.cpus, self.ram)
        self.summary.configure(text=_("{mode} · {threads} threads · {edge} px · {memory} MiB").format(
            mode=self.modes[profile.mode], threads=profile.threads, edge=profile.edge,
            memory=profile.memory_bytes // 2**20))

    def save(self):
        language, values = self.read()
        try:
            if self.parent_choice and self.parent_choice != preview_cache.parent_choice():
                self.cache_path.mkdir(parents=True, exist_ok=True)
                preview_cache.maintain(self.cache_path)
            settings.update_section("shared", {"language": language, "performance": values,
                                               "frame_cache_parent": self.parent_choice})
        except OSError as exc:
            messagebox.showerror(self.title(), str(exc), parent=self)
            return
        self.destroy()
        self.saved()

    def backup(self):
        name = filedialog.asksaveasfilename(parent=self, defaultextension=".json", confirmoverwrite=False,
                                           initialfile="NDEX-settings.json", filetypes=[("JSON", "*.json")])
        if name:
            try:
                maintenance.backup(Path(name), *self.read())
                messagebox.showinfo(self.title(), _("Settings saved."), parent=self)
            except (OSError, ValueError) as exc:
                messagebox.showerror(self.title(), str(exc), parent=self)

    def restore(self):
        name = filedialog.askopenfilename(parent=self, filetypes=[("JSON", "*.json")])
        if not name or not messagebox.askyesno(self.title(), _(
                "Replace language and performance settings? Existing presets will be kept."), parent=self):
            return
        try:
            count = maintenance.restore(Path(name), self.inputs["language"][1])
        except (ValueError, TypeError, AttributeError, KeyError, OSError) as exc:
            messagebox.showerror(self.title(), str(exc), parent=self)
            return
        messagebox.showinfo(self.title(), _("Settings restored. Presets added: {count}").format(count=count),
                            parent=self)
        self.destroy()
        self.saved()

    def poll_gpu(self):
        if not self.gpu_future.done():
            self.gpu_poll = self.after(100, self.poll_gpu)
            return
        self.gpu_poll = None
        gpu = self.gpu_future.result()
        self.gpu_status.configure(text=(f"{gpu.name} · {gpu.memory / 2**30:.1f} GiB VRAM"
                                        if gpu else _("No compatible NVIDIA GPU detected.")))

    def test_device(self):
        """Try the device shown in the list, saved or not."""
        box, devices = self.inputs["device"]
        self.test.state(["disabled"])
        self.test_result.configure(text=_("Testing…"))
        self.test_future = self.worker.submit(maintenance.check_device, devices[box.current()],
                                              lambda process: setattr(self, "test_process", process))
        self.poll_test()

    def poll_test(self):
        if not self.test_future.done():
            self.test_poll = self.after(120, self.poll_test)
            return
        self.test_poll = self.test_process = None
        self.test.state(["!disabled"])
        try:
            text = describe_check(self.test_future.result())
        except FileNotFoundError:
            text = _("NDEX RAW was not found.")
        except subprocess.TimeoutExpired:
            text = _("The test did not finish in time.")
        except OSError as exc:
            text = str(exc)
        self.test_result.configure(text=text)

    def check_updates(self):
        self.check.state(["disabled"])
        self.check.configure(text=_("Checking…"))
        self.update_future = self.worker.submit(maintenance.check_updates)
        self.poll_updates()

    def poll_updates(self):
        if not self.update_future.done():
            self.update_poll = self.after(120, self.poll_updates)
            return
        self.update_poll = None
        self.check.configure(text=_("Check GitHub for updates"))
        self.check.state(["!disabled"])
        try:
            tag = self.update_future.result()
        except (OSError, ValueError, TypeError, AttributeError):
            messagebox.showerror(self.title(), _("Could not check for updates."), parent=self)
            return
        if not tag:
            messagebox.showinfo(self.title(), _("No newer version found."), parent=self)
        elif messagebox.askyesno(self.title(), _("Open the download page for {tag}?").format(tag=tag), parent=self):
            webbrowser.open(maintenance.RELEASES + "/tag/" + tag)

    def open_logs(self):
        try:
            osenv.open_path(crashlog.logs_dir())
        except OSError as exc:
            messagebox.showerror(self.title(), str(exc), parent=self)

    def choose_cache(self):
        parent = filedialog.askdirectory(parent=self, mustexist=True)
        if parent:
            self.set_cache(parent)

    def set_cache(self, parent):
        self.parent_choice = parent
        self.cache_path = preview_cache.location(parent)
        self.path_label.configure(text=str(self.cache_path))
        self.measure()

    def clear_cache(self):
        if messagebox.askyesno(self.title(), _("Remove generated Frame previews and thumbnails? "
                                              "Originals and ratings will be kept."), parent=self):
            self.measure(0)

    def measure(self, limit=None):
        for button in (self.clear, self.choose, self.reset):
            button.state(["disabled"])
        self.future = self.worker.submit(preview_cache.maintain, self.cache_path, limit)
        self.poll()

    def poll(self):
        if not self.future.done():
            self.pending = self.after(80, self.poll)
            return
        self.pending = None
        try:
            size, skipped = self.future.result()
            text = _("Frame cache · {size:.1f} MiB · {skipped} skipped").format(size=size/2**20, skipped=skipped)
        except OSError as exc:
            text = str(exc)
        self.usage.configure(text=text)
        for button in (self.clear, self.choose, self.reset):
            button.state(["!disabled"])

    def destroy(self):
        if self.pending:
            self.after_cancel(self.pending)
        if self.gpu_poll:
            self.after_cancel(self.gpu_poll)
        if self.update_poll:
            self.after_cancel(self.update_poll)
        if self.test_poll:
            self.after_cancel(self.test_poll)
        if self.test_process is not None:
            self.test_process.kill()  # a closed dialog does not wait for the test
        self.worker.shutdown(wait=False, cancel_futures=True)
        super().destroy()
