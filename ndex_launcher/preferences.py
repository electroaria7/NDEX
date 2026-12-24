"""Shared settings dialog. No photo directories are opened during maintenance."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ndex_common import crashlog, osenv, performance, preview_cache, settings
from ndex_common.i18n import _, configured_language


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
        self.modes = dict(zip(performance.MODES, (_("Auto"), _("Power saving"), _("Balanced"), _("High performance"))))
        self.combo(general, _("Language"), "language", dict(parent._language_choices()))
        self.combo(general, _("Performance mode"), "mode", self.modes)
        self.combo(general, _("AI denoise device"), "device",
                   {"auto": _("Auto · GPU then CPU"), "CPU": _("CPU only"), "GPU": _("GPU only")})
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
        self.worker.shutdown(wait=False, cancel_futures=True)
        super().destroy()
