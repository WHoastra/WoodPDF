# WoodPDF

Fast, self-contained desktop PDF editor for Windows. No cloud, no
subscriptions, no browser. By **Whoastra Labs LLC**.

Built with Python, PySide6 (Qt6), and PyMuPDF.

## Run from source

```powershell
py -3.10 -m venv .venv          # 3.10+ works; 3.12 recommended
.venv\Scripts\python -m pip install -r requirements.txt
python tools\make_icon.py        # generate the app icon (once)
run.bat                          # or: .venv\Scripts\python -m woodpdf.main
```

## Build the .exe

Two flavors:

```powershell
# 1) Single-folder build — fastest startup. The exe ONLY works together
#    with the rest of the dist\WoodPDF folder (its _internal\ runtime);
#    distribute the whole folder (zip it), never the exe alone.
.venv\Scripts\pyinstaller WoodPDF.spec
# output: dist\WoodPDF\WoodPDF.exe

# 2) Portable single-file build — one self-contained exe you can copy
#    anywhere (USB stick, another PC). Starts a few seconds slower
#    because it self-extracts to %TEMP% on launch.
.venv\Scripts\pyinstaller --distpath dist-onefile WoodPDF-onefile.spec
# output: dist-onefile\WoodPDF.exe
```

> Copying just the exe out of the **folder** build produces
> *"Failed to load Python DLL …\_internal\python310.dll"* on other
> machines — use the single-file build for copy-around portability.

Then build the installer with [Inno Setup 6](https://jrsoftware.org/isinfo.php):

```powershell
iscc installer.iss
# output: Output\WoodPDF-1.0.0-setup.exe
```

The installer adds a Start Menu shortcut and (optionally) registers WoodPDF
in the "Open with" menu for `.pdf` files.

## Feature map

| Area | Where |
|---|---|
| Viewing | continuous / single / two-page spread, fit width/page, Ctrl+wheel zoom, dark/sepia/white reading modes |
| Navigation | thumbnails sidebar (drag to reorder), bookmarks panel, Ctrl+G go-to, Ctrl+F search with highlight-all |
| Editing | Edit-text tool (E), text boxes (T), image insert, crop tool, find & replace (Ctrl+H), headers/footers/page numbers |
| Annotations | highlight (H) / underline (U) / strikethrough, sticky notes (N), ink (D — press Enter to commit strokes), rect/ellipse/line/arrow/callout, stamps, flatten, XFDF export |
| Forms | click fields to fill, tab list in sidebar, FDF/XFDF/CSV import & export, flatten, overlay text for flat forms |
| Signatures | draw / type / image signatures stored DPAPI-encrypted in `%APPDATA%\WoodPDF\signatures`, place anywhere, PKCS#12 signing + verification (optional `pip install pyHanko`) |
| Pages | merge, split, extract range, insert blank / from PDF, rotate, delete, reorder via thumbnails |
| Convert | PDF→PNG/JPG/TIFF (DPI selectable), images→PDF, PDF→text, HTML→PDF, Word→PDF (needs MS Word), PDF/A (needs Ghostscript) |
| Security | AES-256 open + permissions passwords, permission toggles, password removal, true redaction, metadata editor / stripper |
| OCR | Tesseract-based searchable text layer, language picker, scanned-page detection, batch ([UB-Mannheim build](https://github.com/UB-Mannheim/tesseract/wiki) recommended) |
| Watermarks | text or image, opacity / rotation / scale, all / odd / even / custom ranges |
| Compare | side-by-side, overlay diff (red = removed, green = added), text diff report |
| Print | Ctrl+P, page ranges, annotations on/off, renders pages as 300-DPI images for problem-PDF reliability |

## Optional external tools

| Tool | Enables | Install |
|---|---|---|
| Tesseract OCR | OCR menu | UB-Mannheim build, or set path in Edit ▸ Settings |
| Ghostscript | PDF/A export | ghostscript.com |
| Microsoft Word | DOCX→PDF | Office |
| pyHanko (`pip install pyHanko`) | cryptographic signing/verification | optional Python package |

## Data locations

- Config: `%APPDATA%\WoodPDF\config.json`
- Saved signatures (DPAPI-encrypted): `%APPDATA%\WoodPDF\signatures\`
- Crash-recovery autosaves: `%APPDATA%\WoodPDF\autosave\`

## Development notes

- `woodpdf/core/` — engine layer (pure fitz/pikepdf, no Qt except signature rendering)
- `woodpdf/ui/` — PySide6 UI
- Undo/redo is snapshot-based (bounded at 20 steps) in `core/document.py`
- Smoke test: `$env:QT_QPA_PLATFORM='offscreen'; .venv\Scripts\python tools\smoke_test.py`
