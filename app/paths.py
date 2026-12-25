"""Resource path resolution for both source and PyInstaller onefile builds."""
import os
import sys


def app_dir():
    """Directory containing the running script or the PyInstaller onefile bundle."""
    if getattr(sys, "frozen", False):
        return sys._MEIPASS
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource(*parts):
    """Absolute path to a bundled resource (pandoc, CSS, CSL, ...)."""
    return os.path.join(app_dir(), *parts)


def executable_path():
    """Path of the running executable (used for Windows context menu registration)."""
    if getattr(sys, "frozen", False):
        return sys.executable
    return os.path.abspath(sys.argv[0])


def pandoc_exe():
    return resource("pandoc", "pandoc.exe")


def crossref_exe():
    return resource("pandoc", "pandoc-crossref.exe")


def preview_css():
    return resource("assets", "preview.css")


def default_csl():
    return resource("assets", "gb-t-7714-2015-numeric-bilingual-zh.csl")
