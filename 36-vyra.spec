# PyInstaller build for the Windows executable.
#
# mediapipe ships native libraries and graph/data files that PyInstaller cannot
# infer from imports alone, so the whole package is collected. The hand model is
# added explicitly at the path vyra.paths looks for.

from PyInstaller.utils.hooks import collect_all

datas = [
    ("models/hand/hand_landmarker.task", "models/hand"),
    ("assets/vyra.ico", "assets"),
]

mp_datas, mp_binaries, mp_hiddenimports = collect_all("mediapipe")
datas += mp_datas
binaries = mp_binaries
hiddenimports = mp_hiddenimports + [
    "pynput.keyboard._win32",
    "pynput.mouse._win32",
]

a = Analysis(
    ["src/vyra/main.py"],
    pathex=["src"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # matplotlib is not used by VYRA, but mediapipe imports it at the top of
    # mediapipe.tasks.python.vision.drawing_utils, which the vision package
    # imports on load. Excluding it breaks the frozen executable at startup, so
    # it ships with the rest.
    excludes=[
        "tkinter",
        "PyQt5",
        "PyQt6",
        "PySide2",
        "pandas",
        "scipy",
        # Qt modules VYRA never imports. Leaving them out keeps the single file
        # from doubling in size.
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuick3D",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtMultimedia",
        "PySide6.QtPdf",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.Qt3DCore",
        "PySide6.QtBluetooth",
        "PySide6.QtPositioning",
        "PySide6.QtSql",
        "PySide6.QtTest",
        "PySide6.QtDesigner",
        "PySide6.QtHelp",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="VYRA",
    icon="assets/vyra.ico",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
