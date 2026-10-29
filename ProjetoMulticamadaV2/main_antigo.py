"""Interface ANTIGA (otimizador generico). Mantida so para consulta.
Use  python main.py  (ou  python analisador.py) para o motor atual."""
import sys
import os

#caminho raiz
caminho_raiz = os.path.dirname(os.path.abspath(__file__))
sys.path.append(caminho_raiz)

from PyQt5.QtWidgets import QApplication
from gui.main_window import AnalisadorMulticamada


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = AnalisadorMulticamada()
    window.show()
    sys.exit(app.exec_())