import os
import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView

APP_NAME = "InvoiceVault"
REGISTER_FILE = "GreenBox_InvoiceRegister_Typeahead_Filters.html"


def resource_path(filename: str) -> Path:
    """Find bundled data in both PyInstaller 6 and older layouts."""
    candidates = []
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        candidates.append(Path(bundle_dir) / filename)

    exe_dir = Path(sys.executable).resolve().parent
    candidates.extend([
        exe_dir / filename,
        exe_dir / "_internal" / filename,
        Path(__file__).resolve().parent / filename,
    ])

    for candidate in candidates:
        if candidate.is_file():
            return candidate
    searched = "\n".join(str(p) for p in candidates)
    raise FileNotFoundError(
        f"Could not locate {filename}. Searched:\n{searched}"
    )


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("Green Box International")

    try:
        html_path = resource_path(REGISTER_FILE)
    except FileNotFoundError as exc:
        QMessageBox.critical(None, "Invoice Register file missing", str(exc))
        return 1

    data_dir = Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppDataLocation
    ))
    data_dir.mkdir(parents=True, exist_ok=True)
    storage_dir = data_dir / "web-storage"
    cache_dir = data_dir / "web-cache"
    storage_dir.mkdir(exist_ok=True)
    cache_dir.mkdir(exist_ok=True)

    profile = QWebEngineProfile("InvoiceVaultProfile", app)
    profile.setPersistentStoragePath(str(storage_dir))
    profile.setCachePath(str(cache_dir))
    profile.setPersistentCookiesPolicy(
        QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
    )

    view = QWebEngineView()
    view.setStyleSheet("background: white;")
    view.setAttribute
    page = QWebEnginePage(profile, view)
    page.setBackgroundColor(QColor("#ffffff"))
    view.setPage(page)

    window = QMainWindow()
    window.setWindowTitle("GREEN BOX INTERNATIONAL | Invoice Register")
    window.resize(1500, 900)
    window.setCentralWidget(view)

    def load_finished(ok: bool) -> None:
        if not ok:
            QMessageBox.critical(
                window,
                "Invoice Register could not load",
                "The HTML register file was found, but the embedded browser "
                "could not load it. Please send this error screenshot to support."
            )

    view.loadFinished.connect(load_finished)
    view.load(QUrl.fromLocalFile(str(html_path)))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
