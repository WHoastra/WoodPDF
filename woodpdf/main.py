"""WoodPDF entry point."""

import sys


def main():
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QIcon

    from woodpdf import APP_NAME, ORG_NAME
    from woodpdf.config import config
    from woodpdf.theme import stylesheet
    from woodpdf.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setStyleSheet(stylesheet(config.get("theme", "dark")))

    import os
    icon_path = os.path.join(os.path.dirname(__file__), "assets",
                             "woodpdf.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    window = MainWindow()
    window.show()

    # open PDFs passed on the command line (file association / "open with")
    for arg in sys.argv[1:]:
        if arg.lower().endswith(".pdf"):
            window.open_path(arg)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
