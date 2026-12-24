"""Open every program of a packaged release on an X display and check its window.

Usage: python3 tests/smoke_gui.py RELEASE_FOLDER [SCREENSHOT_FOLDER]
Linux only. Starts its own Xvfb display and uses disposable app data.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

APPS = ("Launcher", "One", "Image_Manager", "Auto_Selector", "RAW", "Frame")


def main():
    release = Path(sys.argv[1]).resolve()
    shots = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
    display = ":87"
    server = subprocess.Popen(["Xvfb", display, "-screen", "0", "1600x1000x24"], stderr=subprocess.DEVNULL)
    time.sleep(1)
    manager = subprocess.Popen(["openbox"], env=dict(os.environ, DISPLAY=display), stderr=subprocess.DEVNULL)
    failed = []
    try:
        for name in APPS:
            title = "NDEX " + name.replace("_", " ")
            with tempfile.TemporaryDirectory() as home:
                env = dict(os.environ, DISPLAY=display, HOME=home, XDG_DATA_HOME=f"{home}/data")
                app = subprocess.Popen([str(release / f"NDEX_{name}")], env=env)
                deadline = time.monotonic() + 30
                found = False
                while not found and app.poll() is None and time.monotonic() < deadline:
                    time.sleep(.5)
                    found = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", f"^{title}$"],
                                           env=env, capture_output=True).returncode == 0
                time.sleep(2)
                if shots:
                    shots.mkdir(parents=True, exist_ok=True)
                    subprocess.run(["import", "-window", "root", str(shots / f"{name}.png")], env=env, check=True)
                if not found or app.poll() is not None:
                    failed.append(title)
                app.terminate()
                app.wait(20)
                print(f"{title}: {'FAILED' if title in failed else 'window shown'}", flush=True)
    finally:
        manager.terminate()
        server.terminate()
    if failed:
        raise SystemExit(f"No window: {', '.join(failed)}")


if __name__ == "__main__":
    main()
