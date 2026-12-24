"""Optional NVIDIA CUDA driver discovery. No toolkit, subprocess or Qt dependency."""
import ctypes as ct
from dataclasses import dataclass
from functools import lru_cache
import sys


@dataclass(frozen=True)
class Device:
    index: int
    name: str
    memory: int


@lru_cache(maxsize=1)
def driver():
    if sys.platform == "win32":
        return ct.WinDLL("nvcuda.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    return ct.CDLL("libcuda.so.1")


def call(symbol, *args):
    try:
        status = getattr(driver(), symbol)(*args)
    except AttributeError as error:
        raise RuntimeError(f"Missing CUDA driver function: {symbol}") from error
    if status:
        raise RuntimeError(f"{symbol}: CUDA error {status}")


@lru_cache(maxsize=1)
def best_device():
    try:
        call("cuInit", 0)
        count = ct.c_int()
        call("cuDeviceGetCount", ct.byref(count))
        devices = []
        for ordinal in range(count.value):
            index, size, major = ct.c_int(), ct.c_size_t(), ct.c_int()
            name = ct.create_string_buffer(256)
            call("cuDeviceGet", ct.byref(index), ordinal)
            call("cuDeviceGetAttribute", ct.byref(major), 75, index)  # compute capability major
            if major.value < 6:
                continue
            call("cuDeviceGetName", name, len(name), index)
            call("cuDeviceTotalMem_v2", ct.byref(size), index)
            devices.append(Device(index.value, name.value.decode("utf-8", "replace"), size.value))
        return max(devices, key=lambda gpu: gpu.memory, default=None)
    except (OSError, RuntimeError):
        return None
