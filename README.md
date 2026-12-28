# InvoiceVault – Offline PDF Invoice Manager

## MVP Features
- Windows desktop GUI with dashboard and invoice table
- Select a PDF folder and bulk scan invoices (including subfolders)
- Local SQLite database; no cloud/API/internet needed at runtime
- SHA-256 duplicate detection
- PDF text extraction using PyMuPDF
- Search, status filter, edit/review extracted fields, open original PDF
- Export records to XLSX or CSV
- OCR-required status for image-only/scanned PDFs

## Important extraction limitation
This MVP uses general heuristics for text PDFs. Invoice formats vary widely, so extracted vendor, invoice number, dates and amounts should be reviewed. Scanned PDFs are flagged `Needs OCR`; OCR engine integration is not included in this first MVP yet. It never fabricates missing fields.

## Run from source
1. Install Python 3.11+ on Windows.
2. Open Command Prompt in this folder.
3. Run: `python -m pip install -r requirements.txt`
4. Run: `python invoicevault.py`

## Build Windows EXE
Run `build_windows.bat` on Windows. It creates `dist\InvoiceVault\InvoiceVault.exe` (folder-based bundle).

## Local database
`invoicevault.db` is created beside the script/EXE. Back it up by closing the app and copying this file.

## Test
Use a test folder with several text-based PDFs and one scanned PDF. Confirm new imports, duplicate skipping, editing, opening PDFs and XLSX/CSV export. Validate extraction against source invoices before accounting use.
