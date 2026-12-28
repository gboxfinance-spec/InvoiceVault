@echo off
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --windowed --name InvoiceVault --collect-all PySide6 invoicevault.py
echo.
echo Build complete. Check dist\InvoiceVault\InvoiceVault.exe
pause
