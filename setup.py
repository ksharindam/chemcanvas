import os
import platform
import subprocess
import sys

from setuptools import setup
from setuptools.command.build_py import build_py

ROOT = os.path.dirname(os.path.abspath(__file__))


def generate_ui():
    ui = os.path.join(ROOT, "data", "mainwindow.ui")
    out = os.path.join(ROOT, "chemcanvas", "ui_mainwindow.py")
    for binding in ("PyQt6", "PyQt5"):
        try:
            __import__(binding + ".uic")
        except ImportError:
            continue
        subprocess.check_call([sys.executable, "-m", binding + ".uic.pyuic", "-o", out, ui])
        return
    raise RuntimeError("PyQt6 (or PyQt5) is required to compile data/mainwindow.ui")


class BuildPy(build_py):
    def run(self):
        generate_ui()
        super().run()


if platform.system() == "Linux":
    data_files = [
        ("share/applications", ["data/chemcanvas.desktop"]),
        ("share/icons/hicolor/scalable/apps", ["data/chemcanvas.svg"]),
        ("share/mime/packages", ["data/chemcanvas-mime.xml"]),
    ]
else:
    data_files = []

setup(cmdclass={"build_py": BuildPy}, data_files=data_files)
