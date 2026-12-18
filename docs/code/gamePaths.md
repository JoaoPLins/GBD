# gamePaths.py

Tells every module where the game's files are. Run from source, the data sits next to the `GBD_Python` folder; in a PyInstaller build it is unpacked beside the program. Modules import these paths instead of working them out from their own `__file__`, which points elsewhere in a build.

## Values

| Name | Meaning |
| --- | --- |
| `FROZEN` | True when running as a built .exe (PyInstaller sets `sys.frozen`). |
| `PROJECT_DIR` | The folder holding `QgizFiles` and `Art`: `GBD_Python_project/` from source, `sys._MEIPASS` (the `_internal` folder) in a build. |
| `WRITE_DIR` | Where the game writes its own files (debug log, `crash_log.txt`): `PROJECT_DIR` from source, the .exe's folder in a build. |
| `DATA_DIR` | `PROJECT_DIR/QgizFiles`: map, CSV and JSON data. |
| `ART_DIR` | `PROJECT_DIR/Art`: images. |

No functions.
