from __future__ import annotations

import logging
import sys
import threading

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from coffe_expo_apk_builder.infrastructure.logging_setup import log_event, sanitize
from coffe_expo_apk_builder.ui.icons import render_brand_icon
from coffe_expo_apk_builder.ui.main_window import CoffeMainWindow


def _install_exception_hooks(window: CoffeMainWindow) -> None:
    def _handle_uncaught(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        clean = sanitize(str(exc_value) or exc_type.__name__)
        log_event(
            window.logger,
            logging.ERROR,
            "application.unhandled_exception",
            operation="runtime",
            status="error",
            exc_info=(exc_type, exc_value, exc_tb),
            error=clean,
        )
        QTimer.singleShot(
            0,
            lambda: window.notify(f"Erro inesperado tratado com segurança: {clean}", "red"),
        )

    def _handle_thread_uncaught(args: threading.ExceptHookArgs) -> None:
        _handle_uncaught(args.exc_type, args.exc_value, args.exc_traceback)

    sys.excepthook = _handle_uncaught
    threading.excepthook = _handle_thread_uncaught


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName("Coffe Expo Apk Builder")
    application.setOrganizationName("Coffe")
    application.setOrganizationDomain("local.coffe")
    application.setStyle("Fusion")
    application.setWindowIcon(render_brand_icon())
    window = CoffeMainWindow()
    _install_exception_hooks(window)
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
