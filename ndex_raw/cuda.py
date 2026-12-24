"""Six FP32 convolutions using the display driver's CUDA API and packaged PTX."""
from contextlib import contextmanager
import ctypes as ct
from pathlib import Path

import numpy as np

from ndex_common.nvidia import best_device, call


def tile_size(free_bytes):
    # Two 24-channel scratch buffers. Leave room for the desktop and other apps.
    if free_bytes < 512 * 2**20:
        return 168
    if free_bytes < 2 * 2**30:
        return 320
    return 624


def _allocate(size):
    address = ct.c_uint64()
    call("cuMemAlloc_v2", ct.byref(address), ct.c_size_t(size))
    return address


def _upload(data, address=None):
    data = np.ascontiguousarray(data, dtype=np.float32)
    if address is None:
        address = _allocate(data.nbytes)
    call("cuMemcpyHtoD_v2", address, ct.c_void_p(data.ctypes.data), ct.c_size_t(data.nbytes))
    return address


@contextmanager
def compiled():
    gpu = best_device()
    if gpu is None:
        raise RuntimeError("No compatible CUDA device")
    # Own a private context for this photo on the calling thread. Destroying it
    # releases all allocations, including after cancellation or partial setup.
    context = ct.c_void_p()
    call("cuCtxCreate_v2", ct.byref(context), 0, gpu.index)
    try:
        yield Model()
    finally:
        call("cuCtxDestroy_v2", context)


class Model:
    def __init__(self):
        module, self.kernel = ct.c_void_p(), ct.c_void_p()
        ptx = Path(__file__).with_name("bayer_conv.ptx").read_bytes()
        call("cuModuleLoadData", ct.byref(module), ct.c_char_p(ptx))
        call("cuModuleGetFunction", ct.byref(self.kernel), module, b"ndex_conv")
        free, total = ct.c_size_t(), ct.c_size_t()
        call("cuMemGetInfo_v2", ct.byref(free), ct.byref(total))
        self.size = tile_size(free.value)
        self.buffers = [_allocate(24 * self.size**2 * 4) for _ in range(2)]
        self.layers = []
        with np.load(Path(__file__).with_name("bayer_v1.npz"), allow_pickle=False) as data:
            for i in range(6):
                weight, bias = data[f"w{i}"], data[f"b{i}"]
                channels, outputs = (4 if i == 0 else 24), (4 if i == 5 else 24)
                if weight.shape != (outputs, channels, 3, 3) or bias.size != outputs:
                    raise ValueError("Invalid Bayer weights")
                self.layers.append((_upload(weight), _upload(bias), channels, outputs))

    def __call__(self, inputs):
        tile, = inputs
        n = self.size
        if tile.shape != (1, 4, n, n) or tile.dtype != np.float32:
            raise ValueError("Invalid CUDA tile")
        src, dst = self.buffers
        _upload(tile, src)
        for weight, bias, channels, outputs in self.layers:
            values = (src, weight, bias, dst, ct.c_int(n), ct.c_int(channels), ct.c_int(outputs != 4))
            args = (ct.c_void_p * len(values))(*(ct.addressof(x) for x in values))
            call("cuLaunchKernel", self.kernel, (n+31)//32, (n+7)//8, outputs,
                 32, 8, 1, 0, None, args, None)
            src, dst = dst, src
        result = np.empty_like(tile, order="C")
        call("cuMemcpyDtoH_v2", ct.c_void_p(result.ctypes.data), src, ct.c_size_t(result.nbytes))
        return [result]
