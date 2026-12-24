"""Build the portable Linux package on the image from build/linux/Dockerfile.

Usage: python3 build/linux/build_linux.py OUTPUT_FOLDER
"""
import hashlib
import importlib.metadata
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
VERSION = runpy.run_path(str(REPO / "ndex_common/version.py"))["NDEX_VERSION"]


def licenses(target: Path, internal: Path) -> None:
    for package in ("rawpy", "numpy", "lensfunpy", "openvino", "pillow", "PySide6", "shiboken6"):
        found = False
        for item in importlib.metadata.files(package):
            if ".dist-info" in str(item) and any(word in item.name.upper() for word in ("LICENSE", "NOTICE", "COPYING", "THIRD-PARTY")):
                destination = target / package.lower() / item.name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(item.locate(), destination)
                found = True
        if not found:
            print(f"No license file in the {package} wheel; see THIRD_PARTY_NOTICES.md")
    shutil.copytree(REPO / "vendor/lensfun/licenses", target / "lensfunpy", dirs_exist_ok=True)
    (target / "exiftool").mkdir()
    shutil.copy(REPO / "vendor/exiftool/exiftool_files/LICENSE", target / "exiftool")
    # Libraries taken from the build distribution keep their own notices.
    packages = set()
    names = {path.name for path in internal.rglob("*.so*")}
    listing = subprocess.run(["dpkg", "-S", "*.so*"], text=True, capture_output=True, check=True).stdout
    for line in listing.splitlines():
        owner, _, path = line.partition(": ")
        if path.rsplit("/", 1)[-1] in names:
            packages.add(owner.split(":")[0])
    for package in sorted(packages):
        notice = Path("/usr/share/doc") / package / "copyright"
        if notice.is_file():
            (target / "system").mkdir(exist_ok=True)
            shutil.copyfile(notice, target / "system" / f"{package}.txt")


def main() -> None:
    output = Path(sys.argv[1]).resolve()
    name = f"NDEX_v{VERSION}-linux-x86_64"
    with tempfile.TemporaryDirectory() as work:
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", f"{work}/dist",
                        "--workpath", f"{work}/work", str(REPO / "build/linux/ndex.spec")], check=True, cwd=REPO)
        root = output / name
        root.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(f"{work}/dist/NDEX", root, symlinks=True)
    (root / "_internal/vendor/exiftool/exiftool").chmod(0o755)
    docs = root / "Docs"
    docs.mkdir()
    for file in ("README.md", "README.ko.md", "PATCH_NOTES.md", "LICENSE", "TERMS.md", "TERMS.ko.md", "THIRD_PARTY_NOTICES.md"):
        shutil.copyfile(REPO / file, docs / file)
    shutil.copyfile(REPO / "ndex_raw/README.md", docs / "NDEX_RAW.md")
    shutil.copyfile(REPO / "ndex_frame/PATCH_NOTES.md", docs / "FRAME_PATCH_NOTES.md")
    licenses(docs / "Licenses", root / "_internal")
    sums = [f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(root).as_posix()}"
            for path in sorted(root.rglob("*")) if path.is_file() and not path.is_symlink()]
    (root / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    with tarfile.open(output / f"{name}.tar.gz", "w:gz", compresslevel=6) as archive:
        archive.add(root, name)
    print(f"Release ready: {output / name}.tar.gz")


if __name__ == "__main__":
    main()
