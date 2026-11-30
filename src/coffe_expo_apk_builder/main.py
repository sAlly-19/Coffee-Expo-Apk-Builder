from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from coffe_expo_apk_builder.ui.main_window import CoffeMainWindow


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName("Coffe Expo Apk Builder")
    application.setOrganizationName("Coffe")
    application.setOrganizationDomain("local.coffe")
    application.setStyle("Fusion")
    window = CoffeMainWindow()
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
