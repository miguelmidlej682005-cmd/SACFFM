"""
analisador.py — Ponto de entrada da interface NOVA (estilo laboratorio).

Rode:  python analisador.py

Tambem abre com  python main.py.  A interface antiga ficou em  python main_antigo.py
"""

import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QGuiApplication
from PyQt5.QtWidgets import QApplication
from gui.analisador_novo import Analisador


def main():
    # Telas com escala do Windows > 100%: sem isto o Qt5 mistura tamanhos em
    # pixel (nao escalados) com fontes em pontos (escaladas) e a janela fica
    # espremida e ilegivel. Precisa vir ANTES de criar o QApplication.
    """Cria o QApplication com escala de DPI correta e abre a janela principal."""
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except AttributeError:
        pass
    app = QApplication(sys.argv)
    app.setFont(QFont('Segoe UI', 10))   # fonte padrao legivel, em pontos
    win = Analisador()
    win.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
