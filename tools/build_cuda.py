"""Generate bayer_conv.ptx on Linux with CUDA NVRTC 12.2.140. No GPU needed."""
import ctypes as ct
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    lib = ct.CDLL("libnvrtc.so.12")
    program = ct.c_void_p()

    def check(code):
        if code:
            raise RuntimeError(f"NVRTC error {code}")

    source = (root / "tools/bayer_conv.cu").read_bytes()
    check(lib.nvrtcCreateProgram(ct.byref(program), source, b"bayer_conv.cu", 0, None, None))
    try:
        options = (ct.c_char_p * 1)(b"--gpu-architecture=compute_60")
        check(lib.nvrtcCompileProgram(program, len(options), options))
        size = ct.c_size_t()
        check(lib.nvrtcGetPTXSize(program, ct.byref(size)))
        ptx = ct.create_string_buffer(size.value)
        check(lib.nvrtcGetPTX(program, ptx))
        (root / "ndex_raw/bayer_conv.ptx").write_bytes(ptx.value.rstrip() + b"\n")
    finally:
        check(lib.nvrtcDestroyProgram(ct.byref(program)))


if __name__ == "__main__":
    main()
