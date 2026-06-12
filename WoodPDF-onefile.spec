# PyInstaller spec for WoodPDF — ONEFILE build (portable single .exe).
# Slower startup than the folder build (self-extracts to %TEMP%), but the
# exe is fully self-contained and can be copied anywhere on its own.
# Build:  .venv\Scripts\pyinstaller WoodPDF-onefile.spec

a = Analysis(
    ['woodpdf\\main.py'],
    pathex=[],
    binaries=[],
    datas=[('woodpdf\\assets', 'woodpdf\\assets')],
    hiddenimports=['pikepdf', 'pypdf'],
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'numpy.distutils',
              'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
              'PySide6.Qt3DCore', 'PySide6.QtQuick', 'PySide6.QtQml',
              'PySide6.QtMultimedia', 'PySide6.QtCharts'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='WoodPDF',
    icon='woodpdf\\assets\\woodpdf.ico',
    version='version_info.txt',
    debug=False,
    strip=False,
    upx=False,
    console=False,
)
