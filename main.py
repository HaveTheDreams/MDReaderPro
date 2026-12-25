#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MD Reader Pro entry point.

Usage:
    MDReaderPro.exe [file.md]                  # open and render a Markdown file
    MDReaderPro.exe --register                 # add .md right-click menu entry
    MDReaderPro.exe --unregister               # remove right-click menu entry
    MDReaderPro.exe --export-docx file.md [-o out.docx]   # export using saved settings
"""
import ctypes
import os
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from app import registry, renderer
from app.window import MainWindow


def _hide_console():
    if getattr(sys, "frozen", False) and os.name == "nt":
        try:
            ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
        except Exception:
            pass


def main():
    _hide_console()
    app = QApplication(sys.argv)
    args = sys.argv[1:]

    if "--register" in args or "--unregister" in args:
        do_register = "--register" in args
        ok, msg = registry.register() if do_register else registry.unregister()
        QMessageBox.information(None, "MD Reader Pro", msg)
        return 0 if ok else 1

    if "--export-docx" in args:
        idx = args.index("--export-docx")
        if idx + 1 >= len(args):
            QMessageBox.warning(None, "参数错误", "用法: --export-docx <file.md> [-o out.docx]")
            return 1
        md = args[idx + 1]
        out = args[args.index("-o") + 1] if "-o" in args else None
        docx, err = renderer.export_docx(md, out)
        if err:
            QMessageBox.warning(None, "导出失败", err)
            return 1
        QMessageBox.information(None, "导出完成", "Word 文档已生成:\n" + docx)
        return 0

    start_file = next((a for a in args if not a.startswith("-")), None)
    win = MainWindow(start_file)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
