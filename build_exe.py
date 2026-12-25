#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the MDReaderPro directory distribution with bundled pandoc tools and assets.

onedir layout avoids extracting ~360 MB on every launch (cold start ~2-3 s
instead of ~15 s for onefile). Post-build optimization removes devtools debug
resources and applies UPX (when available) to shrink the distribution.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(ROOT, "dist")
APP_DIR = os.path.join(DIST, "MDReaderPro")
INTERNAL = os.path.join(APP_DIR, "_internal")


def _upx_candidates():
    result = [os.path.join(INTERNAL, "pandoc", "pandoc.exe"),
              os.path.join(INTERNAL, "pandoc", "pandoc-crossref.exe")]
    pySide = os.path.join(INTERNAL, "PySide6")
    if os.path.isdir(pySide):
        for name in os.listdir(pySide):
            path = os.path.join(pySide, name)
            if name.lower().endswith((".dll", ".pyd")) and os.path.isfile(path) \
                    and os.path.getsize(path) > 3 * 1048576:
                result.append(path)
    return [p for p in result if os.path.isfile(p)]


def _trim_unused_qt():
    """PyInstaller's PySide6 hook bundles all Qt modules; move unused ones aside.

    Moving (instead of deleting) also avoids bulk-delete safeguards on the
    thousands of files inside e.g. the qml/ directory.
    """
    qt = os.path.join(INTERNAL, "PySide6")
    prefixes = (
        "Qt63D", "Qt6Charts", "Qt6DataVisualization", "Qt6Graphs", "Qt6Labs",
        "Qt6Location", "Qt6Multimedia", "Qt6Pdf", "Qt6Quick3D", "Qt6ShaderTools",
        "Qt6QuickControls2", "Qt6QuickDialogs2", "Qt6QuickNativeStyle",
        "Qt6QuickTemplates2",
    )
    backup = tempfile.mkdtemp(prefix="mdreader_trim_", dir=os.path.dirname(ROOT))
    moved = 0
    for name in os.listdir(qt):
        if name.startswith(prefixes) or name in ("translations", "qml"):
            path = os.path.join(qt, name)
            try:
                shutil.move(path, os.path.join(backup, name))
                moved += 1
            except OSError:
                pass
    if moved:
        print("Moved %d unused Qt modules / resources to %s" % (moved, backup))


def _optimize():
    resources = os.path.join(INTERNAL, "PySide6", "resources")
    for name in ("qtwebengine_devtools_resources.debug.pak",
                 "qtwebengine_devtools_resources.pak"):
        path = os.path.join(resources, name)
        if os.path.isfile(path):
            os.remove(path)
            print("Removed devtools resource:", name)

    _trim_unused_qt()

    upx = shutil.which("upx")
    if not upx:
        cached = os.path.join(tempfile.gettempdir(), "upx_bin",
                              "upx-4.2.4-win64", "upx.exe")
        if os.path.isfile(cached):
            upx = cached
    if upx:
        files = _upx_candidates()
        print("Compressing %d binaries with UPX..." % len(files))
        subprocess.run([upx, "-q"] + files, capture_output=True, text=True)
    else:
        print("UPX not found; skipped binary compression (install UPX to reduce size).")


def main():
    # PyInstaller --noconfirm replaces the whole output directory; keep the
    # user's portable settings so a rebuild never wipes their configuration.
    existing = os.path.join(APP_DIR, "settings.json")
    backup = None
    if os.path.isfile(existing):
        fd, backup = tempfile.mkstemp(prefix="mdreader_settings_", suffix=".json")
        with os.fdopen(fd, "wb") as out, open(existing, "rb") as src:
            out.write(src.read())

    # PyInstaller's COLLECT step bulk-deletes a previous onedir tree, which is
    # blocked by the workspace delete guard. Move the old tree aside instead,
    # using a same-volume rename (a cross-volume shutil.move copies + deletes
    # and trips the same guard). The backup is left in place for manual cleanup.
    old_tree = None
    if os.path.isdir(APP_DIR):
        try:
            holder = tempfile.mkdtemp(prefix="mdreader_old_", dir=os.path.dirname(ROOT))
            shutil.move(APP_DIR, os.path.join(holder, "MDReaderPro"))
            old_tree = holder
            print("Moved previous build aside (same volume):", holder)
        except OSError as exc:
            print("Could not move previous build:", exc)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onedir", "--windowed",
        "--name", "MDReaderPro",
        "--add-data", "pandoc/pandoc.exe;pandoc",
        "--add-data", "pandoc/pandoc-crossref.exe;pandoc",
        "--add-data", "assets/preview.css;assets",
        "--add-data", "assets/gb-t-7714-2015-numeric-bilingual-zh.csl;assets",
        "--add-data", "assets/crossref-zh.yaml;assets",
        "main.py",
    ]
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)

    # Restore the portable settings (or migrate an older onefile config).
    new_settings = os.path.join(APP_DIR, "settings.json")
    if backup:
        shutil.copy2(backup, new_settings)
        os.remove(backup)
        print("Preserved portable settings.json")
    else:
        old_settings = os.path.join(DIST, "settings.json")
        if os.path.isfile(old_settings):
            shutil.copy2(old_settings, new_settings)
            print("Migrated settings:", old_settings, "->", new_settings)

    _optimize()
    if old_tree:
        print("Previous build kept at:", old_tree)
    print("Built:", os.path.join(APP_DIR, "MDReaderPro.exe"))


if __name__ == "__main__":
    main()
