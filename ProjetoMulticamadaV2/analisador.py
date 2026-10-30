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


def _excecao_sem_fechar(tipo, valor, tb):
    """Erro inesperado dentro da interface: mostra a mensagem e continua.
    Sem isto o PyQt5 encerra o programa inteiro na primeira excecao."""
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
    """Cria o QApplication com escala de DPI correta e abre a janela principal."""
    sys.excepthook = _excecao_sem_fechar
    # Telas com escala do Windows > 100%: sem isto o Qt5 mistura tamanhos em
    # pixel (nao escalados) com fontes em pontos (escaladas) e a janela fica
    # espremida e ilegivel. Precisa vir ANTES de criar o QApplication.
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except AttributeError:
        pass
    app = QApplication(sys.argv)
    app.setFont(QFont('Segoe UI', 10))   # fonte padrao legivel, em pontos
    # idioma (ingles por padrao; portugues pela opcao da janela ou SACFFM_LANG=pt)
    from gui.idioma_qt import instalar
    instalar(app)
    from gui.analisador_novo import Analisador
    win = Analisador()
    win.show()
    # guia de inicio (a menos que o usuario tenha marcado 'Nao mostrar novamente')
    from PyQt5.QtCore import QTimer
    QTimer.singleShot(0, win.mostrar_guia_se_preciso)
    codigo = app.exec_()
    # janela fechada no meio de um ajuste: a conta nao pode ser interrompida
    # dentro do scipy, entao sai direto em vez de esperar por ela
    if win.ajuste_em_andamento():
        os._exit(codigo)
    sys.exit(codigo)


if __name__ == '__main__':
    main()
