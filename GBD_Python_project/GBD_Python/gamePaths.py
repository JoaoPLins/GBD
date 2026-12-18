"""Where the game's files are, run from source or as a built .exe (PyInstaller).

From source the data sits next to this folder (GBD_Python_project/QgizFiles and Art). In a build
PyInstaller unpacks it beside the program (sys._MEIPASS), so every module asks here instead of
working it out from its own __file__.
"""
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))

if FROZEN:
    PROJECT_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    # Files the game writes (the debug log) go next to the .exe, not into its bundled data.
    WRITE_DIR = Path(sys.executable).resolve().parent
else:
    PROJECT_DIR = Path(__file__).resolve().parent.parent
    WRITE_DIR = PROJECT_DIR

DATA_DIR = PROJECT_DIR / "QgizFiles"
ART_DIR = PROJECT_DIR / "Art"
