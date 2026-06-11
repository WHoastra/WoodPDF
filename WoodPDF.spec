# PyInstaller spec for WoodPDF (single-folder build for fast startup)
# Build:  .venv\Scripts\pyinstaller WoodPDF.spec

from PyInstaller.utils.hooks import collect_data_files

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
    [],
    exclude_binaries=True,
    name='WoodPDF',
    icon='woodpdf\\assets\\woodpdf.ico',
    version='version_info.txt',
    debug=False,
    strip=False,
    upx=False,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='WoodPDF',
)
