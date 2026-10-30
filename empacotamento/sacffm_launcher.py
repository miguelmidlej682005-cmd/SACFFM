"""
sacffm_launcher.py - ponto de entrada do executavel do SACFFM.

Faz o mesmo que analisador.main(), mais o que so importa no programa
empacotado, sem alterar nenhum arquivo do SACFFM:

  1. Mostra mensagens na tela de carregamento (splash do PyInstaller) e a
     fecha quando a janela principal aparece.
  2. Guarda a biblioteca de materiais na pasta do usuario
     (%APPDATA%\\SACFFM), porque a pasta de instalacao pode ser somente
     leitura. Na primeira execucao copia a biblioteca que vem no instalador.
  3. Grava erros nao tratados em %LOCALAPPDATA%\\SACFFM\\logs e avisa o
     usuario com uma caixa de dialogo (o .exe nao tem console).

Autoteste (sem clicar em nada; grava um relatorio e sai):
    SACFFM.exe --autoteste filme.csv substrato.csv relatorio.txt
Carrega os arquivos com o mesmo leitor da interface, roda o ajuste
automatico de 1 camada e cria/fecha a janela principal fora da tela.

Rodando fora do executavel (python sacffm_launcher.py) tambem funciona:
nesse caso a biblioteca continua em data/ como sempre.
"""

import os
import sys
import shutil
import datetime
import traceback

FROZEN = getattr(sys, 'frozen', False)

try:
    import pyi_splash          # existe so dentro do executavel com splash
except Exception:              # ImportError fora do .exe; KeyError se gerado sem splash
    pyi_splash = None


def _splash(texto):
    if pyi_splash is not None:
        try:
            pyi_splash.update_text(texto)
        except Exception:
            pass


def _fechar_splash():
    global pyi_splash
    if pyi_splash is not None:
        try:
            pyi_splash.close()
        except Exception:
            pass
        pyi_splash = None


def _pasta_usuario(var, padrao):
    base = os.environ.get(var) or os.path.expanduser(padrao)
    pasta = os.path.join(base, 'SACFFM')
    os.makedirs(pasta, exist_ok=True)
    return pasta


def _raiz_codigo():
    if FROZEN:
        return sys._MEIPASS
    # durante o desenvolvimento: SACFFM_SRC aponta para ProjetoMulticamadaV2
    return os.environ.get('SACFFM_SRC',
                          os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       '..', 'ProjetoMulticamadaV2'))


def _registrar_erros():
    logs = os.path.join(_pasta_usuario('LOCALAPPDATA', '~/.local/share'), 'logs')
    os.makedirs(logs, exist_ok=True)

    def hook(tipo, valor, tb):
        texto = ''.join(traceback.format_exception(tipo, valor, tb))
        nome = datetime.datetime.now().strftime('erro_%Y-%m-%d_%H-%M-%S.txt')
        caminho = os.path.join(logs, nome)
        try:
            with open(caminho, 'w', encoding='utf-8') as f:
                f.write(texto)
        except Exception:
            caminho = '(nao foi possivel gravar o log)'
        _fechar_splash()
        try:
            from PyQt5.QtWidgets import QApplication, QMessageBox
            if QApplication.instance() is not None:
                QMessageBox.critical(None, 'SACFFM - erro inesperado',
                                     f'{valor}\n\nDetalhes salvos em:\n{caminho}')
        except Exception:
            pass
        sys.__excepthook__(tipo, valor, tb)

    sys.excepthook = hook


def _biblioteca_no_usuario():
    """Redireciona a biblioteca de materiais para %APPDATA%\\SACFFM."""
    import core.motor_multicamada as mm
    original = os.path.join(_raiz_codigo(), 'data', 'biblioteca_materiais.json')
    destino = os.path.join(_pasta_usuario('APPDATA', '~/.config'),
                           'biblioteca_materiais.json')
    if not os.path.exists(destino) and os.path.exists(original):
        shutil.copyfile(original, destino)
    # carregar_biblioteca() e salvar_na_biblioteca() chamam esta funcao
    # pelo nome do modulo, entao trocar o atributo basta.
    mm.caminho_biblioteca = lambda: destino


def autoteste(filme, substrato, saida):
    """Valida o pacote: leitura, substrato, ajuste e criacao da janela."""
    import time
    linhas = []
    ok = True

    def reg(txt):
        linhas.append(txt)

    try:
        t0 = time.time()
        import numpy as np
        from PyQt5.QtWidgets import QApplication
        if FROZEN:
            _biblioteca_no_usuario()
        from core.motor_multicamada import carregar_biblioteca, caminho_biblioteca
        from gui.analisador_novo import carregar_csv
        from core.substrato import substrato_do_medido
        from core.motor_ajuste import ajustar_auto
        reg(f'imports ok ({time.time() - t0:.1f} s)')
        reg(f'biblioteca: {caminho_biblioteca()} ({len(carregar_biblioteca())} materiais)')
        f = carregar_csv(filme)
        sb = carregar_csv(substrato)
        lam = f[:, 0]
        Ts = np.interp(lam, sb[:, 0], sb[:, 1]) / 100.0
        n_sub, k_sub = substrato_do_medido(lam, Ts)
        t1 = time.time()
        r = ajustar_auto(lam, f[:, 1] / 100.0, n_sub, k_sub)
        if r is None:
            ok = False
            reg('ajuste: nenhum modelo convergiu')
        else:
            p = r.get('params', {})
            reg(f"ajuste ok ({time.time() - t1:.1f} s): modelo={r.get('modelo')}, "
                f"espessura={p.get('espessura', float('nan')):.1f} nm, "
                f"erro total={r.get('erros', {}).get('total', float('nan')):.2f} %T")
        app = QApplication.instance() or QApplication(sys.argv)
        from gui.analisador_novo import Analisador
        w = Analisador()
        w.show()
        app.processEvents()
        w.close()
        reg('janela principal criada e fechada ok')
    except Exception:
        ok = False
        reg(traceback.format_exc())
    reg('RESULTADO: ' + ('OK' if ok else 'FALHOU'))
    with open(saida, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(linhas) + '\n')
    return 0 if ok else 1


def main():
    if len(sys.argv) >= 5 and sys.argv[1] == '--autoteste':
        _fechar_splash()
        raiz = _raiz_codigo()
        if raiz not in sys.path:
            sys.path.insert(0, raiz)
        os.environ.setdefault('MPLBACKEND', 'Qt5Agg')
        sys.exit(autoteste(*sys.argv[2:5]))
    _registrar_erros()
    raiz = _raiz_codigo()
    if raiz not in sys.path:
        sys.path.insert(0, raiz)
    os.environ.setdefault('MPLBACKEND', 'Qt5Agg')

    _splash('Carregando bibliotecas numericas...')
    import numpy, scipy.optimize          # noqa: F401  (so para aquecer o import)
    _splash('Carregando graficos...')
    import matplotlib                     # noqa: F401
    _splash('Carregando interface...')
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QFont, QGuiApplication, QIcon
    from PyQt5.QtWidgets import QApplication

    if FROZEN:
        _biblioteca_no_usuario()

    # mesmas configuracoes de tela de analisador.main()
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except AttributeError:
        pass
    app = QApplication(sys.argv)
    app.setApplicationName('SACFFM')
    app.setFont(QFont('Segoe UI', 10))
    icone = os.path.join(raiz, 'sacffm.ico')
    if os.path.exists(icone):
        app.setWindowIcon(QIcon(icone))

    _splash('Abrindo o SACFFM...')
    from gui.analisador_novo import Analisador
    win = Analisador()
    win.show()
    _fechar_splash()
    from PyQt5.QtCore import QTimer
    QTimer.singleShot(0, win.mostrar_guia_se_preciso)
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
