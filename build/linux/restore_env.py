"""PyInstaller runtime hook: child programs must not load the bundled libraries.

The loader has already read LD_LIBRARY_PATH for this process, so putting the
user's value back only affects what we start (perl, xdg-open, other NDEX apps).
"""
import os

original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
if original is not None:
    os.environ["LD_LIBRARY_PATH"] = original
else:
    os.environ.pop("LD_LIBRARY_PATH", None)
