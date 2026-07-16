"""
analisador.py — Ponto de entrada da interface NOVA (estilo laboratorio).

Rode:  python analisador.py

A interface antiga continua disponivel em  python main.py
"""

import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from PyQt5.QtWidgets import QApplication
from gui.analisador_novo import Analisador


if __name__ == '__main__':
    app = QApplication(sys.argv)
    win = Analisador()
    win.show()
    sys.exit(app.exec_())
