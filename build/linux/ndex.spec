# -*- mode: python ; coding: utf-8 -*-
# Six programs sharing one _internal folder. Run through build_linux.py.
import shutil
from pathlib import Path

import openvino
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules, copy_metadata

repo = Path(SPECPATH).parents[1]
vendor = repo / "vendor/exiftool/exiftool_files"
common = [(str(repo / "assets/branding"), "assets/branding"),
          (str(repo / "ndex_common/locales"), "ndex_common/locales")]
# The vendored tree targets Windows Perl. Keep only the portable modules.
tool = [(str(repo / "build/linux/exiftool"), "vendor/exiftool"),
        (str(vendor / "exiftool.pl"), "vendor/exiftool/exiftool_files"),
        (str(vendor / "LICENSE"), "vendor/exiftool/exiftool_files"),
        (str(vendor / "lib/Image"), "vendor/exiftool/exiftool_files/lib/Image"),
        (str(vendor / "lib/File/RandomAccess.pm"), "vendor/exiftool/exiftool_files/lib/File")]
ov = Path(openvino.__file__).parent / "libs"
ov_libs = [(str(path), "openvino/libs") for pattern in
           ("libopenvino.so*", "libopenvino_intel_cpu_plugin.so", "libopenvino_intel_gpu_plugin.so", "libtbb*.so*")
           for path in ov.glob(pattern)]

APPS = {
    "NDEX_Launcher": dict(script="ndex_launcher/main.py", modules=["ndex_launcher"]),
    "NDEX_One": dict(script="main.py", datas=tool + [(str(repo / "config/settings.json"), "config")]),
    "NDEX_Image_Manager": dict(script="dsb_image_manager/main.py", datas=tool,
                               modules=["dsb_image_manager.dsb_image_manager"]),
    "NDEX_Auto_Selector": dict(script="ndex_auto_selector/main.py", modules=["ndex_auto_selector.ndex_auto_selector"]),
    "NDEX_RAW": dict(
        script="ndex_raw/main.py", modules=["numpy._core"],
        datas=tool + [(str(repo / "ndex_raw/bayer_conv.ptx"), "ndex_raw"),
                      (str(repo / "ndex_raw/bayer_v1.npz"), "ndex_raw"), (str(ov / "cache.json"), "openvino/libs")]
        + collect_data_files("lensfunpy") + copy_metadata("rawpy") + copy_metadata("numpy"),
        binaries=ov_libs + collect_dynamic_libs("rawpy") + collect_dynamic_libs("lensfunpy")),
    "NDEX_Frame": dict(script="ndex_frame/main.py", modules=["ndex_frame"],
                       datas=[(str(repo / "ndex_frame/resources"), "ndex_frame/resources")]),
}
parts = []
for name, app in APPS.items():
    hidden = ["PIL.ImageCms", "PIL._tkinter_finder"]
    for module in ["ndex_common", *app.get("modules", ())]:
        hidden += collect_submodules(module, filter=lambda item: ".tests" not in item)
    a = Analysis([str(repo / app["script"])], pathex=[str(repo)], datas=common + app.get("datas", []),
                 binaries=app.get("binaries", []), hiddenimports=hidden,
                 runtime_hooks=[str(repo / "build/linux/restore_env.py")],
                 excludes=["openvino.tools", "openvino_telemetry"])
    exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name=name, console=False, upx=False)
    parts += [exe, a.binaries, a.datas]
COLLECT(*parts, name="NDEX", upx=False)
