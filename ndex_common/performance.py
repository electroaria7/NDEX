"""Shared performance preferences. Each process uses one immutable startup snapshot."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import sys

from ndex_common import settings

MODES = ("auto", "eco", "balanced", "high")
DEVICES = ("auto", "CPU", "GPU", "CUDA")
EDGES = (0, 1024, 1600, 2048, 2560)
THREADS = (0, 1, 2, 4, 6, 8, 12, 16)
DISK_GIB = (1, 2, 5, 10, 20)
MEMORY_MIB = (0, 32, 64, 128, 256)
DEFAULTS = dict(mode="auto", device="auto", edge=0, threads=0, memory=0, disk=5, prefetch=True, fine=False)
OPTIONS = dict(mode=MODES, device=DEVICES, edge=EDGES, threads=THREADS,
               memory=MEMORY_MIB, disk=DISK_GIB, prefetch=(False, True), fine=(False, True))


def physical_memory() -> int:
    """Physical RAM in MiB, or zero if detection is unavailable."""
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                            ("total", ctypes.c_uint64), ("remaining", ctypes.c_uint64 * 6)]

            status = Status()
            status.length = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return status.total // 2**20
        elif sys.platform.startswith("linux"):
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) // 1024
    except (AttributeError, OSError, ValueError, IndexError):
        pass
    return 0


def preferences() -> dict:
    values = settings.get_section("shared").get("performance")
    values = values if isinstance(values, dict) else {}
    result = DEFAULTS.copy()
    for key, choices in OPTIONS.items():
        value = values.get(key)
        if type(value) is type(DEFAULTS[key]) and value in choices:
            result[key] = value
    return result


@dataclass(frozen=True)
class Profile:
    mode: str
    device: str
    edge: int
    threads: int
    thumbnail_workers: int
    memory_bytes: int
    disk_bytes: int
    prefetch: bool
    fine: bool


def resolve(values: dict, cpus: int, ram: int) -> Profile:
    cpus = max(1, cpus)
    mode = values["mode"]
    if mode == "auto":
        if cpus <= 4 or 0 < ram < 8192:
            mode = "eco"
        elif cpus >= 12 and ram >= 24576:
            mode = "high"
        else:
            mode = "balanced"
    edge, workers, memory = {"eco": (1024, 2, 32), "balanced": (1600, 4, 64),
                             "high": (2048, 8, 128)}[mode]
    count = min(cpus, values["threads"] or workers)
    return Profile(mode, values["device"], values["edge"] or edge, count,
                   min(count, workers // 2), (values["memory"] or memory) * 2**20,
                   values["disk"] * 2**30, values["prefetch"], values["fine"])


current = resolve(DEFAULTS, 8, 0)


def initialize() -> None:
    global current
    current = resolve(preferences(), os.cpu_count() or 1, physical_memory())
