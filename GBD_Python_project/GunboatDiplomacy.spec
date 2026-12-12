# PyInstaller build of the game: `pyinstaller GunboatDiplomacy.spec` from GBD_Python_project/.
# Makes dist/GunboatDiplomacy/ (a folder: the .exe plus _internal/ with Python, the data and art).
# Keep the console for test builds: prints and crash messages show there.

a = Analysis(
    ["GBD_Python/__main__.py"],
    pathex=["GBD_Python"],          # the game imports its modules by bare name
    datas=[("QgizFiles", "QgizFiles"), ("Art", "Art")],
    hiddenimports=[],
    excludes=["pytest", "tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GunboatDiplomacy",
    console=True,
)
coll = COLLECT(exe, a.binaries, a.datas, name="GunboatDiplomacy")
