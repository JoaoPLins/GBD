# Make the game modules importable in tests.
# The game imports its modules by bare name (e.g. `from people import ...`)
# because it is run from inside GBD_Python/, so that folder must be on sys.path.
from pathlib import Path
import sys

PACKAGE_DIR = Path(__file__).resolve().parents[1] / "GBD_Python"
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))

# Tests must never write into the player's real Documents/Gunboat Diplomacy/Saves.
import os
import tempfile

os.environ.setdefault("GBD_SAVE_DIR", tempfile.mkdtemp(prefix="gbd_test_saves_"))
