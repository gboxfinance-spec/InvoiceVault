import sys, os, sqlite3, hashlib, re, csv, threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QTableWidget, QTableWidgetItem, QFileDialog,
    QMessageBox, QProgressBar, QFrame, QHeaderView, QDialog, QFormLayout, QTextEdit,
    QComboBox, QSpinBox, QSplitter)

APP_NAME = "InvoiceVault"
DB_FILE = "invoicevault.db"

def app_dir():
    # Keep the database beside the application for portable use.
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

def db_path():
    return os.path.join(app_dir(), DB_FILE)

def init_db():
    con = sqlite3.connect(db_path())
    con.execute("""CREATE TABLE IF NOT EXISTS invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        file_path TEXT NOT NULL,
        file_hash TEXT NOT NULL UNIQUE,
        vendor TEXT DEFAULT '',
        invoice_no TEXT DEFAULT '',
        invoice_date TEXT DEFAULT '',
        currency TEXT DEFAULT '',
        subtotal TEXT DEFAULT '',
        tax TEXT DEFAULT '',
        total TEXT DEFAULT '',
        status TEXT DEFAULT 'Imported',
        notes TEXT DEFAULT '',
        imported_at TEXT NOT NULL
    )""")
    con.commit()
    con.close()

def file_hash(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()

def extract_pdf(path):
    text=""
    try:
        import fitz
        doc=fitz.open(path)
        text="\n".join(page.get_text("text") for page in doc)
        doc.close()
    except Exception as e:
        return {"status":"Failed: PDF read error", "text":""}
    if not text.strip():
        return {"status":"Needs OCR", "text":""}
    # General-purpose heuristic extraction. Users can review/edit fields.
    lines=[x.strip() for x in text.splitlines() if x.strip()]
    vendor=lines[0][:120] if lines else ""
    invoice_no=""
    date=""
    currency=""
    subtotal=""
    tax=""
    total=""
    for line in lines:
        low=line.lower()
        if not invoice_no and re.search(r'\b(invoice\s*(no|number|#)|inv\s*#|bill\s*no)\b',low):
            m=re.search(r'(?:invoice\s*(?:no|number|#)|inv\s*#|bill\s*no)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9/\-_.]+)',line,re.I)
            if m: invoice_no=m.group(1)
        if not date:
            m=re.search(r'\b(20\d{2}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/](?:20)?\d{2})\b',line)
            if m: date=m.group(1)
        if not currency:
            m=re.search(r'\b(USD|EUR|GBP|PKR|AED|INR|SAR|Rs\.?)\b',line,re.I)
            if m: currency=m.group(1).upper().replace("RS.","PKR").replace("RS","PKR")
        if re.search(r'\b(sub\s*total|subtotal|net\s*amount)\b',low):
            subtotal=last_amount(line)
        if re.search(r'\b(tax|vat|gst)\b',low):
            val=last_amount(line)
            if val: tax=val
        if re.search(r'\b(grand\s*total|total\s*(amount|due)?|amount\s*due)\b',low):
            val=last_amount(line)
            if val: total=val
    return {"vendor":vendor,"invoice_no":invoice_no,"date":date,"currency":currency,
            "subtotal":subtotal,"tax":tax,"total":total,"status":"Extracted","text":text}

def last_amount(line):
    vals=re.findall(r'(?<!\w)(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?(?!\w)',line)
    return vals[-1] if vals else ""

class ScanThread(QThread):
    progress=Signal(int,int,str)
    finished_scan=Signal(int,int)
    def __init__(self, folder, recursive=True):
        super().__init__(); self.folder=folder; self.recursive=recursive
    def run(self):
        files=list(Path(self.folder).rglob("*.pdf") if self.recursive else Path(self.folder).glob("*.pdf"))
        imported=skipped=0
        con=sqlite3.connect(db_path())
        for i,p in enumerate(files,1):
            try:
                digest=file_hash(str(p))
                exists=con.execute("SELECT id FROM invoices WHERE file_hash=?",(digest,)).fetchone()
                if exists: skipped+=1
                else:
                    data=extract_pdf(str(p))
                    con.execute("""INSERT INTO invoices(file_path,file_hash,vendor,invoice_no,invoice_date,currency,subtotal,tax,total,status,imported_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(str(p),digest,data.get("vendor",""),data.get("invoice_no",""),data.get("date",""),data.get("currency",""),data.get("subtotal",""),data.get("tax",""),data.get("total",""),data.get("status","Imported"),datetime.now().strftime("%Y-%m-%d %H:%M")))
                    imported+=1
                con.commit()
            except Exception:
                pass
            self.progress.emit(i,len(files),p.name)
        con.close()
        self.finished_scan.emit(imported,skipped)

class EditDialog(QDialog):
    def __init__(self, row, parent=None):
        super().__init__(parent); self.setWindowTitle("Review / Edit Invoice"); self.setMinimumWidth(480)
        layout=QFormLayout(self)
        self.fields={}
        labels=["Vendor","Invoice No","Invoice Date","Currency","Subtotal","Tax","Total","Status","Notes"]
        keys=["vendor","invoice_no","invoice_date","currency","subtotal","tax","total","status","notes"]
        for label,key in zip(labels,keys):
            w=QLineEdit(str(row.get(key,"") or ""))
            self.fields[key]=w; layout.addRow(label,w)
        btn=QPushButton("Save Changes"); btn.clicked.connect(self.accept); layout.addRow(btn)
    def values(self): return {k:w.text().strip() for k,w in self.fields.items()}

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("InvoiceVault | Offline PDF Invoice Manager")
        self.resize(1180,760); self.folder=""; self.scan_thread=None
        self.setStyleSheet("""
        QMainWindow, QWidget { background:#F4F7FB; color:#1E293B; font-family:'Segoe UI'; font-size:10pt; }
        QFrame#Sidebar { background:#17263D; border-radius:12px; }
        QFrame#Sidebar QLabel { color:#E7EDF7; }
        QPushButton { background:#2563EB; color:white; border:0; border-radius:8px; padding:10px 14px; font-weight:600; }
        QPushButton:hover { background:#1D4ED8; }
        QPushButton#Secondary { background:#E2E8F0; color:#1E293B; }
        QPushButton#Secondary:hover { background:#CBD5E1; }
        QLineEdit, QComboBox { background:white; border:1px solid #D8E1EC; border-radius:8px; padding:9px; }
        QTableWidget { background:white; border:1px solid #E2E8F0; border-radius:10px; gridline-color:#EDF1F6; }
        QHeaderView::section { background:#EEF3F8; color:#475569; border:0; padding:9px; font-weight:600; }
        QProgressBar { background:#E2E8F0; border:0; border-radius:6px; text-align:center; height:14px; }
        QProgressBar::chunk { background:#2563EB; border-radius:6px; }
        """)
        root=QWidget(); self.setCentralWidget(root); outer=QHBoxLayout(root); outer.setContentsMargins(18,18,18,18); outer.setSpacing(16)
        side=QFrame(); side.setObjectName("Sidebar"); side.setFixedWidth(210); sl=QVBoxLayout(side); sl.setContentsMargins(18,20,18,18)
        brand=QLabel("▣  InvoiceVault"); brand.setFont(QFont("Segoe UI",16,QFont.Bold)); sl.addWidget(brand)
        sub=QLabel("OFFLINE INVOICE MANAGER"); sub.setStyleSheet("color:#94A3B8;font-size:8pt;"); sl.addWidget(sub); sl.addSpacing(25)
        for txt in ["▦  Dashboard","▤  All Invoices","⌂  Folder Scanner","⇩  Reports & Export","⚙  Settings"]:
            l=QLabel(txt); l.setStyleSheet("padding:10px 4px;"); sl.addWidget(l)
        sl.addStretch(); off=QLabel("●  Offline • Local SQLite"); off.setStyleSheet("color:#86EFAC;font-size:9pt;"); sl.addWidget(off)
        outer.addWidget(side)
        main=QVBoxLayout(); outer.addLayout(main,1)
        top=QHBoxLayout(); title=QVBoxLayout(); h=QLabel("Invoice Dashboard"); h.setFont(QFont("Segoe UI",22,QFont.Bold)); title.addWidget(h)
        self.subtitle=QLabel("Your invoices, organized locally."); self.subtitle.setStyleSheet("color:#64748B;"); title.addWidget(self.subtitle)
        top.addLayout(title); top.addStretch()
        self.scan_btn=QPushButton("＋  Scan Invoice Folder"); self.scan_btn.clicked.connect(self.choose_folder); top.addWidget(self.scan_btn)
        main.addLayout(top)
        cards=QHBoxLayout(); self.card_labels=[]
        for name in ["Total Invoices","Total Vendors","Needs Review"]:
            card=QFrame(); card.setStyleSheet("QFrame{background:white;border:1px solid #E5EAF1;border-radius:12px;}")
            cv=QVBoxLayout(card); cv.setContentsMargins(16,14,16,14); lab=QLabel(name); lab.setStyleSheet("color:#64748B;"); val=QLabel("0"); val.setFont(QFont("Segoe UI",20,QFont.Bold)); cv.addWidget(lab); cv.addWidget(val); cards.addWidget(card); self.card_labels.append(val)
        main.addLayout(cards)
        searchrow=QHBoxLayout(); self.search=QLineEdit(); self.search.setPlaceholderText("Search vendor, invoice number, date, amount or file name…"); self.search.textChanged.connect(self.load_rows)
        self.status_filter=QComboBox(); self.status_filter.addItems(["All Status","Extracted","Needs OCR","Failed: PDF read error","Imported"]); self.status_filter.currentTextChanged.connect(self.load_rows)
        searchrow.addWidget(self.search,1); searchrow.addWidget(self.status_filter); main.addLayout(searchrow)
        self.table=QTableWidget(0,9); self.table.setHorizontalHeaderLabels(["Vendor","Invoice No","Date","Currency","Subtotal","Tax","Total","Status","PDF File"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows); self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.table.doubleClicked.connect(self.edit_selected)
        main.addWidget(self.table,1)
        bottom=QHBoxLayout(); self.progress=QProgressBar(); self.progress.setValue(0); self.progress.setVisible(False); bottom.addWidget(self.progress,1)
        self.edit_btn=QPushButton("Review / Edit"); self.edit_btn.setObjectName("Secondary"); self.edit_btn.clicked.connect(self.edit_selected); bottom.addWidget(self.edit_btn)
        self.open_btn=QPushButton("Open PDF"); self.open_btn.setObjectName("Secondary"); self.open_btn.clicked.connect(self.open_pdf); bottom.addWidget(self.open_btn)
        self.export_btn=QPushButton("Export Excel / CSV"); self.export_btn.clicked.connect(self.export_data); bottom.addWidget(self.export_btn)
        main.addLayout(bottom); self.load_rows()
    def load_rows(self):
        con=sqlite3.connect(db_path()); con.row_factory=sqlite3.Row
        q=self.search.text().lower().strip(); status=self.status_filter.currentText()
        rows=con.execute("SELECT * FROM invoices ORDER BY id DESC").fetchall(); con.close()
        filtered=[]
        for r in rows:
            d=dict(r)
            if status!="All Status" and d["status"]!=status: continue
            if q and not any(q in str(d.get(k,"")).lower() for k in ["vendor","invoice_no","invoice_date","total","file_path","currency"]): continue
            filtered.append(d)
        self.table.setRowCount(len(filtered))
        for i,d in enumerate(filtered):
            vals=[d["vendor"],d["invoice_no"],d["invoice_date"],d["currency"],d["subtotal"],d["tax"],d["total"],d["status"],os.path.basename(d["file_path"])]
            for j,v in enumerate(vals):
                item=QTableWidgetItem(str(v or "")); item.setData(Qt.ItemDataRole.UserRole,d["id"]); self.table.setItem(i,j,item)
        con=sqlite3.connect(db_path()); total=con.execute("SELECT COUNT(*) FROM invoices").fetchone()[0]; vendors=con.execute("SELECT COUNT(DISTINCT vendor) FROM invoices WHERE vendor!=''").fetchone()[0]; review=con.execute("SELECT COUNT(*) FROM invoices WHERE status!='Extracted'").fetchone()[0]; con.close()
        self.card_labels[0].setText(str(total)); self.card_labels[1].setText(str(vendors)); self.card_labels[2].setText(str(review))
    def choose_folder(self):
        folder=QFileDialog.getExistingDirectory(self,"Select Invoice PDF Folder")
        if not folder: return
        self.folder=folder; self.subtitle.setText("Scanning: "+folder); self.scan_btn.setEnabled(False); self.progress.setVisible(True); self.progress.setValue(0)
        self.scan_thread=ScanThread(folder); self.scan_thread.progress.connect(self.scan_progress); self.scan_thread.finished_scan.connect(self.scan_done); self.scan_thread.start()
    def scan_progress(self,i,n,name):
        self.progress.setMaximum(max(1,n)); self.progress.setValue(i); self.progress.setFormat(f"{i}/{n}  •  {name}")
    def scan_done(self,imported,skipped):
        self.scan_btn.setEnabled(True); self.progress.setVisible(False); self.load_rows()
        QMessageBox.information(self,"Scan Complete",f"New invoices imported: {imported}\nDuplicates skipped: {skipped}\n\nReview any records marked Needs OCR or Failed.")
    def selected_id(self):
        items=self.table.selectedItems()
        return items[0].data(Qt.ItemDataRole.UserRole) if items else None
    def edit_selected(self):
        iid=self.selected_id()
        if not iid: QMessageBox.information(self,"Select Invoice","Please select an invoice row first."); return
        con=sqlite3.connect(db_path()); con.row_factory=sqlite3.Row; row=dict(con.execute("SELECT * FROM invoices WHERE id=?",(iid,)).fetchone()); con.close()
        dlg=EditDialog(row,self)
        if dlg.exec():
            vals=dlg.values(); con=sqlite3.connect(db_path())
            con.execute("UPDATE invoices SET vendor=?,invoice_no=?,invoice_date=?,currency=?,subtotal=?,tax=?,total=?,status=?,notes=? WHERE id=?",
                (vals["vendor"],vals["invoice_no"],vals["invoice_date"],vals["currency"],vals["subtotal"],vals["tax"],vals["total"],vals["status"],vals["notes"],iid))
            con.commit(); con.close(); self.load_rows()
    def open_pdf(self):
        iid=self.selected_id()
        if not iid: return
        con=sqlite3.connect(db_path()); path=con.execute("SELECT file_path FROM invoices WHERE id=?",(iid,)).fetchone()[0]; con.close()
        if os.path.exists(path): os.startfile(path)
        else: QMessageBox.warning(self,"Missing PDF","Original PDF path is no longer available.")
    def export_data(self):
        path,kind=QFileDialog.getSaveFileName(self,"Export Invoice Records","InvoiceVault_Export.xlsx","Excel (*.xlsx);;CSV (*.csv)")
        if not path: return
        con=sqlite3.connect(db_path()); con.row_factory=sqlite3.Row; rows=[dict(x) for x in con.execute("SELECT vendor,invoice_no,invoice_date,currency,subtotal,tax,total,status,file_path,notes,imported_at FROM invoices ORDER BY id")]; con.close()
        try:
            if path.lower().endswith(".csv") or "CSV" in kind:
                if not path.lower().endswith(".csv"): path+=".csv"
                with open(path,"w",newline="",encoding="utf-8-sig") as f:
                    w=csv.DictWriter(f,fieldnames=list(rows[0].keys()) if rows else ["vendor","invoice_no","invoice_date","currency","subtotal","tax","total","status","file_path","notes","imported_at"]); w.writeheader(); w.writerows(rows)
            else:
                if not path.lower().endswith(".xlsx"): path+=".xlsx"
                from openpyxl import Workbook
                wb=Workbook(); ws=wb.active; ws.title="Invoices"
                headers=list(rows[0].keys()) if rows else ["vendor","invoice_no","invoice_date","currency","subtotal","tax","total","status","file_path","notes","imported_at"]
                ws.append(headers)
                for row in rows: ws.append([row.get(k,"") for k in headers])
                ws.freeze_panes="A2"; ws.auto_filter.ref=ws.dimensions
                for col in ws.columns:
                    ws.column_dimensions[col[0].column_letter].width=min(36,max(14,max(len(str(c.value or "")) for c in col)+2))
                wb.save(path)
            QMessageBox.information(self,"Export Complete","Records exported successfully.")
        except Exception as e: QMessageBox.critical(self,"Export Error",str(e))

if __name__=="__main__":
    init_db()
    app=QApplication(sys.argv); app.setApplicationName(APP_NAME)
    win=MainWindow(); win.show(); sys.exit(app.exec())
