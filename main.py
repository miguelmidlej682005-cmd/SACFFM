"""
main.py — Entry point of the graphical interface (laboratory style).

Run:  python main.py
"""

import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QGuiApplication
from PyQt5.QtWidgets import QApplication


def _excecao_sem_fechar(tipo, valor, tb):
    """Unexpected error inside the interface: show the message and carry on.
    Without this PyQt5 closes the whole program at the first exception."""
    import traceback
    texto = ''.join(traceback.format_exception(tipo, valor, tb))
    sys.stderr.write(texto)
    try:
        from PyQt5.QtWidgets import QMessageBox
        if QApplication.instance() is not None:
            QMessageBox.critical(None, 'SACFFM - erro inesperado',
                                 f'{valor}\n\nO programa continua aberto. Detalhes:\n{texto[-1500:]}')
    except Exception:
        pass


def main():
    """Create the QApplication with the correct DPI scaling and open the main window."""
    sys.excepthook = _excecao_sem_fechar
    # Screens with Windows scaling > 100%: without this Qt5 mixes sizes in
    # pixels (not scaled) with fonts in points (scaled) and the window ends up
    # squeezed and unreadable. Must come BEFORE creating the QApplication.
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except AttributeError:
        pass
    app = QApplication(sys.argv)
    app.setFont(QFont('Segoe UI', 10))   # readable default font, in points
    # language (English by default; Portuguese through the window option or SACFFM_LANG=pt)
    from gui.language_qt import instalar
    instalar(app)
    from gui.main_window import Analisador
    win = Analisador()
    win.show()
    # start guide (unless the user has ticked 'Do not show again')
    from PyQt5.QtCore import QTimer
    QTimer.singleShot(0, win.mostrar_guia_se_preciso)
    codigo = app.exec_()
    # window closed in the middle of a fit: the computation cannot be interrupted
    # inside scipy, so exit right away instead of waiting for it
    if win.ajuste_em_andamento():
        os._exit(codigo)
    sys.exit(codigo)


if __name__ == '__main__':
    main()
