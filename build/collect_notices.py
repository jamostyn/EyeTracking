"""Copy the licence files of the libraries the app is built with into notices/libraries/, so the
build puts them inside the app (build/gaze_items.spec). The licences change with the library
version, so they are read from the installed packages on the building machine, never typed here.
Fails when a library has no licence file (an app that cannot carry the notice is not built).

Usage (from the project folder, before PyInstaller):  python build/collect_notices.py
"""
import importlib.metadata as metadata
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIBRARIES = os.path.join(ROOT, "notices", "libraries")
PACKAGES = ("opencv-python-headless", "numpy", "pillow")
NAMES = ("LICENSE", "LICENCE", "COPYING", "NOTICE")


def is_licence(parts) -> bool:
    """A file inside the package's .dist-info folder that holds a licence text."""
    return (len(parts) > 1 and parts[0].endswith(".dist-info")
            and (parts[1] == "licenses" or parts[-1].upper().startswith(NAMES)))


def collect(packages=PACKAGES, into=LIBRARIES, distribution=metadata.distribution) -> dict:
    """-> {package: number of licence files copied}. Raises SystemExit on a package with none."""
    if os.path.isdir(into):
        shutil.rmtree(into)
    counts = {}
    for name in packages:
        found = distribution(name)
        copied = 0
        for entry in found.files or ():
            if not is_licence(entry.parts):
                continue
            target = os.path.join(into, name, *entry.parts[1:])
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(found.locate_file(entry), target)
            copied += 1
        if not copied:
            raise SystemExit(f"No licence file found in the installed package {name}.")
        counts[name] = copied
    return counts


def main() -> int:
    for name, count in collect().items():
        print(f"{name}: {count} licence files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
