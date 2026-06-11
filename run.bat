@echo off
rem Launch WoodPDF from the development venv
cd /d "%~dp0"
.venv\Scripts\python.exe -m woodpdf.main %*
