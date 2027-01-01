import os
import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView

APP_NAME = "InvoiceVault"
REGISTER_FILE = "GreenBox_InvoiceRegister_Typeahead_Filters.html"


def resource_path(filename: str) -> Path:
    # The workflow packages the HTML beside the executable.
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / filename
    return Path(__file__).resolve().parent / filename


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("Green Box International")

    html_path = resource_path(REGISTER_FILE)
    if not html_path.is_file():
        QMessageBox.critical(
            None,
            "Invoice Register not found",
            f"Could not find the register interface:\n{html_path}\n\n"
            "Please reinstall or extract the complete InvoiceVault folder."
        )
        return 1

    # Keep the embedded browser's local storage in the user's AppData folder,
    # not beside the EXE, so ordinary application updates do not overwrite it.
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
    page = QWebEnginePage(profile, view)
    view.setPage(page)

    window = QMainWindow()
    window.setWindowTitle("GREEN BOX INTERNATIONAL | Invoice Register")
    window.resize(1500, 900)
    window.setCentralWidget(view)
    view.load(QUrl.fromLocalFile(str(html_path)))
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
