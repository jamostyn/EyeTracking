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
import sysconfig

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


def find_runtime_texts(prefix=None, stdlib=None) -> dict:
    """-> {folder name in libraries/: licence file} for Python and Tcl/Tk, read from the building
    machine's Python. Python's text is LICENSE.txt in its library folder (Windows: the install
    folder); Tcl/Tk's is license.terms in the Tcl or Tk library folder (tcl8.6, tk8.6, or tcl/ on
    Windows). A missing one is None; `collect_runtime` stops on it."""
    prefix = prefix or sys.base_prefix
    stdlib = stdlib or sysconfig.get_paths()["stdlib"]
    python = next((p for p in (os.path.join(stdlib, "LICENSE.txt"), os.path.join(prefix, "LICENSE.txt"))
                   if os.path.isfile(p)), None)
    tcl = None
    for base in (os.path.join(prefix, "lib"), os.path.join(prefix, "tcl")):
        if not os.path.isdir(base):
            continue
        for folder in sorted(os.listdir(base)):          # tcl8.6 before tk8.6
            if not folder.startswith(("tcl", "tk")):
                continue
            for where, _dirs, files in os.walk(os.path.join(base, folder)):
                if "license.terms" in files:
                    tcl = tcl or os.path.join(where, "license.terms")
    return {"python": python, "tcl-tk": tcl}


def collect_runtime(into=LIBRARIES, found=None) -> dict:
    """Copy Python's and Tcl/Tk's licence texts into libraries/<name>/. Raises SystemExit if one is missing
    (Tcl/Tk's licence asks for its copyright notice in every copy)."""
    found = find_runtime_texts() if found is None else found
    for name, source in found.items():
        if not source:
            raise SystemExit(f"No licence file found for {name} in the building machine's Python.")
    for name, source in found.items():
        os.makedirs(os.path.join(into, name), exist_ok=True)
        shutil.copyfile(source, os.path.join(into, name, os.path.basename(source)))
    return {name: os.path.basename(source) for name, source in found.items()}


def main() -> int:
    for name, count in collect().items():
        print(f"{name}: {count} licence files")
    for name, file in collect_runtime().items():
        print(f"{name}: {file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
